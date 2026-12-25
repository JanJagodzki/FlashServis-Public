"""Road-based ordering shared with the existing OSRM routing provider."""

import math
import secrets
from flask import jsonify, session
from myapp.models import db, ServiceJob, Client, ServiceSetPlan
from myapp.views.auto_sets import address_choices, resolve_origin, road_matrix, snapshot
from myapp.views.dashboard.coordinates import _parse_coordinates

def ordered_points(distances, durations, loop=True):
    n = len(distances)
    if any(v is None for matrix in (distances, durations) for row in matrix for v in row):
        raise ValueError(
            "Nie wszystkie punkty mają połączenie drogowe. Sprawdź lokalizacje w zestawie."
        )
    remaining = set(range(1, n))
    order = [0]
    while remaining:
        nxt = min(
            remaining, key=lambda i: (durations[order[-1]][i], distances[order[-1]][i], i)
        )
        order.append(nxt)
        remaining.remove(nxt)

    def cost(seq):
        path = seq + ([0] if loop else [])
        return sum(durations[a][b] for a, b in zip(path, path[1:]))

    # Improve the closed or open route using directed road costs.
    for _ in range(20):
        best = cost(order)
        candidate = None
        for a in range(1, n - 1):
            for b in range(a + 1, n):
                trial = order[:a] + list(reversed(order[a : b + 1])) + order[b + 1 :]
                score = cost(trial)
                if score < best - 0.001:
                    best = score
                    candidate = trial
        if candidate is None:
            break
        order = candidate
    return order[1:]

def sort_set_route(service_set, data, start):
    expected = session.get("_auto_set_csrf", "")
    if not expected or not secrets.compare_digest(str(data.get("csrf", "")), expected):
        return jsonify(ok=False, error="Odśwież stronę i spróbuj ponownie."), 400
    try:
        pairs = (
            db.session.query(ServiceJob, Client)
            .join(Client, Client.id == ServiceJob.client_id)
            .filter(ServiceJob.set_id == service_set.id)
            .order_by(ServiceJob.id)
            .all()
        )
        if not pairs:
            return jsonify(ok=True, order=[])
        from myapp.views.saved_plan import saved_plan

        if saved_plan(service_set.id, [j for j, c in pairs])[0]:
            return jsonify(
                ok=False, error="Kolejność i plan dni są już zapisane z kreatora."
            ), 409
        groups = {}
        for job, c in pairs:
            loc = _parse_coordinates(c.coordinates)
            if not loc or not all(math.isfinite(v) for v in loc):
                raise ValueError("Uzupełnij lokalizację klienta w zestawie przed sortowaniem.")
            groups.setdefault(c.id, dict(coords=loc, jobs=[], client=c))["jobs"].append(job)
        if len(groups) > 60:
            raise ValueError("Jednocześnie można ułożyć trasę do 60 lokalizacji.")
        saved = _parse_coordinates(service_set.starting_point_coords)
        if start == service_set.starting_point_text and saved:
            origin = saved
        elif data.get("start_choice"):
            origin = resolve_origin(
                dict(origin_address=start, origin_choice=data["start_choice"])
            )["coords"]
        else:
            return jsonify(ok=True, needs_start_choice=True, choices=address_choices(start))
        before = {j.id: snapshot(j) + [j.kp_order] for j, c in pairs}
        grouped = list(groups.values())
        distances, durations = road_matrix([origin] + [g["coords"] for g in grouped])
        indices = ordered_points(distances, durations, data.get("loop", True) is not False)
        # Lock and recheck before writing, after the external routing request.
        locked = (
            ServiceJob.query.filter(ServiceJob.set_id == service_set.id)
            .order_by(ServiceJob.id)
            .populate_existing()
            .with_for_update()
            .all()
        )
        Client.query.filter(Client.id.in_(groups)).order_by(
            Client.id
        ).populate_existing().with_for_update().all()
        if {j.id: snapshot(j) + [j.kp_order] for j in locked} != before:
            db.session.rollback()
            return jsonify(
                ok=False,
                error="Zestaw zmienił się podczas obliczania trasy. Spróbuj ponownie.",
            ), 409
        jobs = [j for i in indices for j in grouped[i - 1]["jobs"]]
        for i, j in enumerate(jobs, 1):
            j.kp_order = i
        obsolete = db.session.get(ServiceSetPlan, service_set.id)
        if obsolete:
            db.session.delete(obsolete)
        db.session.commit()
        return jsonify(ok=True, order=[dict(job_id=j.id) for j in jobs])
    except ValueError as exc:
        db.session.rollback()
        return jsonify(ok=False, error=str(exc)), 400
