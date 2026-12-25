"""Preview-first daily visit planner. No writes until explicit confirmation."""

import hashlib
import math
import secrets
import requests
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from flask import (
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import text, func
from sqlalchemy.orm import joinedload
from myapp import db
from myapp.models import Client, ServiceJob, ServiceSet, ServiceSetPlan
from myapp.views.dashboard.coordinates import _parse_coordinates

from myapp.views.route_distances import distance, road_matrix, UnroutablePoint
from myapp.views.route_parameters import (
    minute,
    clock,
    parse_parameters,
    snapshot,
    eligible_client,
    plan_payload,
)

def parameters(form):
    return parse_parameters(form, today())

def today():
    return datetime.now(ZoneInfo("Europe/Warsaw")).date()

def address_choices(query):
    from myapp.utils.geocoding import OPENCAGE_API_KEY, OPENCAGE_URL

    if not 3 <= len(query) <= 200:
        raise ValueError("Wpisz miejscowość, ulicę i numer adresu startowego.")
    try:
        response = requests.get(
            OPENCAGE_URL,
            params=dict(
                q=query,
                key=OPENCAGE_API_KEY,
                countrycode="pl",
                language="pl",
                limit=5,
                address_only=1,
                no_annotations=1,
                no_record=1,
            ),
            timeout=(5, 15),
        )
        response.raise_for_status()
        choices = []
        for item in response.json().get("results", []):
            geometry = item.get("geometry", {})
            lat, lon = float(geometry["lat"]), float(geometry["lng"])
            if (
                not math.isfinite(lat)
                or not math.isfinite(lon)
                or not -90 <= lat <= 90
                or not -180 <= lon <= 180
            ):
                continue
            label = str(item.get("formatted") or query)[:200]
            token = signer().dumps(
                dict(kind="origin", query=query, label=label, coords=[lat, lon])
            )
            choices.append(dict(label=label, token=token))
        if not choices:
            raise ValueError()
        return choices
    except requests.RequestException, ValueError, TypeError, KeyError:
        raise ValueError(
            "Nie znaleziono adresu lub wyszukiwanie jest niedostępne. Podaj dokładniejszy adres i spróbuj ponownie."
        ) from None

def resolve_origin(p):
    try:
        origin = signer().loads(p["origin_choice"], max_age=1800)
        if origin.get("kind") != "origin" or origin["query"] != p["origin_address"]:
            raise ValueError()
        return origin
    except BadSignature, SignatureExpired, ValueError, KeyError, TypeError:
        raise ValueError(
            "Wyszukaj adres startowy i wybierz wynik. Po zmianie adresu wyszukaj go ponownie."
        ) from None

class BatchedRoadMatrix:
    """Fetch road costs only for rows visited by the planner, in bounded batches."""

    def __init__(self, points):
        self.points = points
        self.cache = {}
        self.invalid = set()

    def fetch(self, a, targets):
        targets = [i for i in targets if i != a and i not in self.invalid]
        if not targets:
            return
        indices = [a] + targets
        try:
            distances, durations = road_matrix([self.points[i] for i in indices])
        except UnroutablePoint:
            if len(targets) == 1:
                road_matrix([self.points[a], self.points[a]])
                self.invalid.add(targets[0])
            else:
                mid = len(targets) // 2
                self.fetch(a, targets[:mid])
                self.fetch(a, targets[mid:])
            return
        for j, index in enumerate(indices):
            self.cache[a, index] = (distances[0][j], durations[0][j])
            self.cache[index, a] = (distances[j][0], durations[j][0])

    def value(self, a, b, metric):
        if a in self.invalid or b in self.invalid:
            return None
        if a == b:
            return 0
        if (a, b) not in self.cache:
            left = (a // 30) * 30
            right = (b // 30) * 30
            indices = sorted(
                {
                    i
                    for start in (left, right)
                    for i in range(start, min(start + 30, len(self.points)))
                    if i not in self.invalid
                }
            )
            try:
                distances, durations = road_matrix([self.points[i] for i in indices])
                for i, source in enumerate(indices):
                    for j, target in enumerate(indices):
                        self.cache[source, target] = (distances[i][j], durations[i][j])
            except UnroutablePoint:
                self.fetch(a, indices)
        if a in self.invalid or b in self.invalid:
            return None
        return self.cache[a, b][metric]

    def matrix(self, metric):
        owner = self

        class Row:
            def __init__(self, a):
                self.a = a

            def __getitem__(self, b):
                return owner.value(self.a, b, metric)

        class Matrix:
            def __getitem__(self, a):
                return Row(a)

        return Matrix()

def candidate_jobs(p):
    from myapp.views.client_routes.queries import filtered_service_jobs

    expanded = p["near_clients_km"] is not None or bool(
        p["region"] and p["outside_km"] is not None
    )
    return filtered_service_jobs(
        "", "", p["due_to"], "" if expanded else p["region"], "" if expanded else p["county"]
    ).filter(ServiceJob.completed.is_not(True))

def propose(p):
    from myapp.views.client_routes.queries import (
        _needle_ascii_lower_no_prefix as normalize_area,
    )
    from myapp.utils.fuel_prices import petrol_quote

    origin = resolve_origin(p)
    coords = origin["coords"]
    query = candidate_jobs(p).options(
        joinedload(ServiceJob.client), joinedload(ServiceJob.equipment)
    )
    groups = {}
    skipped = Counter()
    for job in query.order_by(ServiceJob.scheduled_date, ServiceJob.id).all():
        c = job.client
        if not eligible_client(c):
            skipped["Nieaktywny lub zakończony klient"] += 1
            continue
        in_region = not p["region"] or normalize_area(c.voivodeship) == normalize_area(
            p["region"]
        )
        in_county = not p["county"] or normalize_area(c.county) == normalize_area(p["county"])
        primary = in_region and in_county
        origin_extra = bool(p["region"] and not in_region and p["outside_km"] is not None)
        if not primary and not origin_extra and p["near_clients_km"] is None:
            continue
        loc = _parse_coordinates(c.coordinates)
        if not loc or not all(math.isfinite(v) for v in loc):
            skipped["Brak poprawnej lokalizacji"] += 1
            continue
        if p["radius"] is not None and distance(coords, loc) > p["radius"] + 0.2:
            skipped["Poza zasięgiem dojazdu"] += 1
            continue
        group = groups.setdefault(
            c.id,
            dict(
                client=c,
                coords=loc,
                jobs=[],
                due=job.scheduled_date,
                primary=primary,
                origin_extra=origin_extra,
            ),
        )
        group["jobs"].append(job)
    base = [g for g in groups.values() if g["primary"]]
    remaining = []
    for g in groups.values():
        g["origin_extra"] = (
            g["origin_extra"] and distance(coords, g["coords"]) <= p["outside_km"] + 0.2
        )
        possible_near = p["near_clients_km"] is not None and any(
            distance(b["coords"], g["coords"]) <= p["near_clients_km"] + 0.2 for b in base
        )
        if g["primary"] or g["origin_extra"] or possible_near:
            remaining.append(g)
    points = [coords] + [g["coords"] for g in remaining]
    if len(remaining) > 60:
        batched = BatchedRoadMatrix(points)
        distances, durations = batched.matrix(0), batched.matrix(1)
    else:
        try:
            distances, durations = road_matrix(points) if remaining else ([[0]], [[0]])
        except UnroutablePoint:
            batched = BatchedRoadMatrix(points)
            distances, durations = batched.matrix(0), batched.matrix(1)
    reachable = []
    begin = minute(p["start"])
    end = minute(p["finish"]) - p["buffer"]
    for index, g in enumerate(remaining, 1):
        g["index"] = index
        g["duration"] = p["duration"] * len({j.equipment_id for j in g["jobs"]})
        if any(
            matrix[a][b] is None for matrix in (distances, durations) for a, b in [(0, index)]
        ):
            skipped["Brak trasy drogowej"] += len(g["jobs"])
            continue
        if p["radius"] is not None and distances[0][index] > p["radius"] * 1000:
            skipped["Poza zasięgiem dojazdu"] += len(g["jobs"])
            continue
        if g["origin_extra"] and distances[0][index] > p["outside_km"] * 1000:
            g["origin_extra"] = False
        if begin + math.ceil(durations[0][index] / 60) + g["duration"] > end:
            skipped["Wizyta z dojazdem nie mieści się w jednym dniu"] += len(g["jobs"])
            continue
        reachable.append(g)
    selected_base = []
    near_allowed = set()

    def eligible(g):
        if g["primary"] or g["origin_extra"] or g["index"] in near_allowed:
            return True
        if p["near_clients_km"] is None:
            return False
        for anchor in selected_base:
            if distance(anchor["coords"], g["coords"]) > p["near_clients_km"] + 0.2:
                continue
            road = distances[anchor["index"]][g["index"]]
            if road is not None and road <= p["near_clients_km"] * 1000:
                near_allowed.add(g["index"])
                return True
        return False

    def schedule(pool, expand):
        remaining = list(pool)
        stops = []
        days = []
        day_stops = []
        selected = []
        pos = 0
        elapsed = begin
        day_km = 0
        day = date.fromisoformat(p["day"])

        def close_day():
            back = 0
            returned = elapsed
            days.append(
                dict(
                    date=day.isoformat(),
                    label=day.strftime("%d.%m.%Y"),
                    stops=list(day_stops),
                    km=day_km + back,
                    back_km=back,
                    return_time=clock(returned),
                    minutes=returned - begin,
                )
            )

        while remaining and (p["visits"] is None or len(stops) < p["visits"]):

            def key(g):
                near = distances[pos][g["index"]]
                if near is not None:
                    near = near
                else:
                    near = float("inf")
                travel = durations[pos][g["index"]]
                if travel is not None:
                    travel = travel
                else:
                    travel = float("inf")
                # Route from each day's start; honor an explicitly selected due-date priority.
                if p["priority"] == "oldest":
                    return (g["due"], near, travel, g["client"].id)
                return (near, travel, g["due"], g["client"].id)

            candidates = [g for g in remaining if not expand or eligible(g)]
            chosen = None
            for group in sorted(candidates, key=key):
                index = group["index"]
                if distances[pos][index] is None or durations[pos][index] is None:
                    continue
                leg = distances[pos][index] / 1000
                back = 0
                travel = math.ceil(durations[pos][index] / 60)
                finish = elapsed + travel + group["duration"]
                if (
                    p["max_km"] is None or day_km + leg + back <= p["max_km"]
                ) and finish <= end:
                    chosen = group
                    break
            if chosen is None:
                if not day_stops:
                    break
                close_day()
                day += timedelta(days=1)
                day_stops = []
                pos = 0
                elapsed = begin
                day_km = 0
                continue
            stop = dict(
                client=chosen["client"],
                jobs=chosen["jobs"],
                arrival=clock(elapsed + travel),
                departure=clock(finish),
                duration=chosen["duration"],
                km=leg,
                due=chosen["due"],
                day=day.isoformat(),
                day_label=day.strftime("%d.%m.%Y"),
            )
            stops.append(stop)
            day_stops.append(stop)
            selected.append(chosen)
            if chosen["primary"]:
                selected_base.append(chosen)
            remaining.remove(chosen)
            pos = chosen["index"]
            day_km += leg
            elapsed = finish
        if day_stops:
            close_day()
        return stops, days, remaining, selected

    stops, days, remaining, selected = schedule(reachable, True)
    # Nearby clients become eligible after selecting anchors. Re-route the final
    # selection from the start so an added closer client can lead the route.
    routed, routed_days, unplaced, _ = schedule(selected, False)
    if not unplaced:
        stops, days = routed, routed_days
    skipped["Poza limitem klientów, kilometrów lub dodatkowym zasięgiem"] += sum(
        len(g["jobs"]) for g in remaining
    )
    km = sum(d["km"] for d in days)
    if p["fuel_l100"] is not None:
        quote = petrol_quote()
    else:
        quote = None
    if p["fuel_l100"] is not None:
        liters = km * p["fuel_l100"] / 100
    else:
        liters = None
    return dict(
        stops=stops,
        days=days,
        origin=origin,
        origin_coords=coords,
        skipped={k: v for k, v in skipped.items() if v},
        km=km,
        back_km=sum(d["back_km"] for d in days),
        fuel_liters=liters,
        fuel_quote=quote,
        fuel_cost=liters * quote["price"] if liters is not None and quote else None,
        return_time=days[-1]["return_time"] if days else p["start"],
        minutes=sum(d["minutes"] for d in days),
        jobs=sum(len(s["jobs"]) for s in stops),
    )

def signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="auto-set-proposal-v5-transfer")

def register_auto_sets(bp):
    @bp.route("/zestawy/automatyczne", methods=["GET", "POST"])
    @login_required
    def automatic_set():
        csrf = session.setdefault("_auto_set_csrf", secrets.token_urlsafe(24))
        if request.method == "POST" and not secrets.compare_digest(
            request.form.get("csrf", ""), csrf
        ):
            abort(400, description="Odśwież formularz i spróbuj ponownie.")
        if request.method == "POST" and request.form.get("action") == "save":
            try:
                payload = signer().loads(request.form.get("proposal", ""), max_age=1800)
                if payload.get("kind") != "proposal":
                    raise ValueError("Przygotuj nową propozycję zestawu.")
                if payload["user"] != current_user.id:
                    abort(403)
                p = payload["params"]
                if date.fromisoformat(p["day"]) < today():
                    raise ValueError("Wybrany dzień już minął. Przygotuj nową propozycję.")
                # Serializes retries across workers, without adding a database table.
                lock = int(hashlib.sha256(payload["nonce"].encode()).hexdigest()[:15], 16)
                db.session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock})
                ids = [row[0] for row in payload["snapshots"]]
                jobs = (
                    ServiceJob.query.filter(ServiceJob.id.in_(ids))
                    .order_by(ServiceJob.id)
                    .populate_existing()
                    .with_for_update()
                    .all()
                )
                client_ids = sorted({j.client_id for j in jobs})
                Client.query.filter(Client.id.in_(client_ids)).order_by(
                    Client.id
                ).populate_existing().with_for_update().all()
                by_id = {j.id: j for j in jobs}
                hidden = Client.hidden_service_client_ids()
                if len(jobs) != len(ids) or any(
                    snapshot(by_id[row[0]]) != row
                    or by_id[row[0]].client_id in hidden
                    or not eligible_client(by_id[row[0]].client)
                    for row in payload["snapshots"]
                ):
                    raise ValueError(
                        "Dane wizyt zmieniły się od przygotowania propozycji. Wygeneruj ją ponownie."
                    )
                s = ServiceSet(
                    name=p["name"],
                    execution_date=date.fromisoformat(p["day"]),
                    starting_point_text=payload["origin_label"],
                    starting_point_coords=",".join(map(str, payload["origin_coords"])),
                    ending_point=None,
                    search_voivodeship=p["region"],
                    search_county=p["county"],
                    search_date_from=None,
                    search_date_to=date.fromisoformat(p["due_to"]),
                )
                db.session.add(s)
                db.session.flush()
                previous_sets = {job.set_id for job in jobs if job.set_id is not None}
                moved_clients = {job.client_id for job in jobs}
                for i, jid in enumerate(ids, 1):
                    job = by_id[jid]
                    job.set_id = s.id
                    job.kp_order = i
                    job.visit_scheduled = True
                    job.start_time = None
                    job.end_time = None
                db.session.flush()
                for old_id in sorted(previous_sets):
                    old_set = db.session.get(ServiceSet, old_id)
                    remaining_clients = {
                        cid
                        for (cid,) in db.session.query(ServiceJob.client_id)
                        .filter(ServiceJob.set_id == old_id)
                        .all()
                    }
                    if old_set:
                        old_set.clients = [
                            c
                            for c in old_set.clients
                            if c.id not in moved_clients or c.id in remaining_clients
                        ]
                s.clients = list({j.client_id: j.client for j in jobs}.values())
                db.session.add(ServiceSetPlan(set_id=s.id, payload=payload["plan"]))
                db.session.commit()
                flash(
                    "Zestaw utworzony. Przypisane wizyty są oznaczone jako umówione.",
                    "success",
                )
                return redirect(url_for("zestawy.druk_kp", set_id=s.id))
            except BadSignature, SignatureExpired:
                db.session.rollback()
                flash("Propozycja wygasła lub jest niepoprawna. Przygotuj nową.", "warning")
            except ValueError as exc:
                db.session.rollback()
                flash(str(exc), "warning")
            return redirect(url_for("zestawy.automatic_set"))
        values = dict(
            day=today().isoformat(),
            due_to=(today() + timedelta(days=30)).isoformat(),
            start="08:00",
            finish="16:00",
            radius="",
            outside_km="",
            near_clients_km="",
            visits="",
            duration=40,
            max_km="",
            buffer=30,
            priority="",
            name="",
            region="",
            county="",
            origin_address="",
            origin_choice="",
            fuel_l100="",
        )
        result = None
        token = None
        error = None
        choices = []
        if request.method == "POST":
            values.update(request.form)
            try:
                if request.form.get("action") == "locate":
                    choices = address_choices(
                        (request.form.get("origin_address") or "").strip()
                    )
                    values["origin_choice"] = ""
                else:
                    p = parameters(request.form)
                    values.update(p)
                    origin = resolve_origin(p)
                    choices = [dict(label=origin["label"], token=p["origin_choice"])]
                    result = propose(p)
                    if result["stops"]:
                        token = signer().dumps(
                            dict(
                                kind="proposal",
                                user=current_user.id,
                                nonce=secrets.token_hex(16),
                                params=p,
                                origin_label=origin["label"],
                                origin_coords=result["origin_coords"],
                                plan=plan_payload(result),
                                snapshots=[
                                    snapshot(j)
                                    for stop in result["stops"]
                                    for j in stop["jobs"]
                                ],
                            )
                        )
            except ValueError as exc:
                error = str(exc)
        clients = Client.query.order_by(Client.name, Client.id).all()
        regions = sorted(
            {
                c.voivodeship.strip().lower()
                for c in clients
                if c.voivodeship and c.voivodeship.strip()
            }
        )
        counties = sorted(
            {c.county.strip().lower() for c in clients if c.county and c.county.strip()}
        )
        for field in ("region", "county"):
            values[field] = (values.get(field) or "").strip().lower()
        return render_template(
            "auto_set.html",
            values=values,
            result=result,
            proposal=token,
            error=error,
            csrf=csrf,
            choices=choices,
            regions=regions,
            counties=counties,
            today=today().isoformat(),
        )
