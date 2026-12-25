import re
from datetime import datetime
from flask import current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from myapp.models import Client, Equipment, ServiceJob, ServiceRecord, ServiceSet, db
from myapp.utils.postal_loader import df_postal, dynamic_voivodeships
from myapp.views.zestawy_routes.blueprint import zestawy_bp
from sqlalchemy import func

PL_FROM = "ĄĘÓŁŚŻŹĆŃąęółśżźćń"

PL_TO = "AEOLSZZCNaeolszzcn"

def _col_key(col):
    # zdejmij prefiksy + znormalizuj (Postgres)
    no_pref = func.regexp_replace(
        col,
        r"^\s*(woj(?:ew[oó]dztwo|\.)?[:\-]?\s+|pow(?:iat|\.)[:\-]?\s+|m\.\s+|miasto[:\-]?\s+|gm\.?\s+|gmina[:\-]?\s+)",
        "",
        "i",
    )
    return func.lower(func.translate(no_pref, PL_FROM, PL_TO))

def _needle_key(s: str) -> str:
    s = re.sub(
        r"^\s*(woj(?:ew[oó]dztwo|\.)?[:\-]?\s+|pow(?:iat|\.)[:\-]?\s+|m\.\s+|miasto[:\-]?\s+|gm\.?\s+|gmina[:\-]?\s+)",
        "",
        (s or ""),
        flags=re.I,
    )
    return s.translate(str.maketrans(PL_FROM, PL_TO)).lower().strip()

@zestawy_bp.route(
    "/zestawy", endpoint="zestawy"
)  # endpoint = "zestawy" dla url_for("zestawy.zestawy")
@login_required
def zestawy_list():
    tab = request.args.get("tab", "aktualne")  # "aktualne" | "archiwalne"

    # Filtr po archiwizacji
    if tab == "archiwalne":
        q = ServiceSet.query.filter(ServiceSet.is_complete.is_(True))
    else:
        q = ServiceSet.query.filter(ServiceSet.is_complete.is_(False))

    sets = q.order_by(ServiceSet.execution_date.desc().nullslast(), ServiceSet.id.desc()).all()

    # Liczniki UMÓWIONE/ZAKOŃCZONE liczone po ServiceJob.set_id (w obrębie zestawu)
    rows = []
    for s in sets:
        umowione = (
            db.session.query(ServiceJob)
            .filter(ServiceJob.set_id == s.id, ServiceJob.completed.is_(False))
            .count()
        )

        zakonczone = (
            db.session.query(ServiceJob)
            .filter(ServiceJob.set_id == s.id, ServiceJob.completed.is_(True))
            .count()
        )

        rows.append({"set": s, "umowione": umowione, "zakonczone": zakonczone})

    # 🔴 TO MUSI BYĆ "return", ten brak powoduje Twój TypeError
    return render_template("zestawy.html", tab=tab, rows=rows)

@zestawy_bp.route("/zestawy/<int:set_id>/wpisy")
@login_required
def zestaw_wpisy(set_id: int):
    from datetime import datetime

    # jeśli nie używasz gdzieś w breadcrumbach/nagłówku, możesz pominąć ten query:
    service_set = db.get_or_404(ServiceSet, set_id)

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100000, type=int)

    name = (request.args.get("client") or "").strip()
    df_str = (request.args.get("date_from") or "").strip()
    dt_str = (request.args.get("date_to") or "").strip()
    # akceptuj obie nazwy, bo szablon używa "voivodeship"
    voiv = (request.args.get("region") or request.args.get("voivodeship") or "").strip()
    county = (request.args.get("county") or "").strip()

    def _parse_date(s: str):
        if not s:
            return None
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            return None

    date_from = _parse_date(df_str)
    date_to = _parse_date(dt_str)

    any_filter = bool(name or date_from or date_to or voiv or county)

    jobs = []
    pagination = None

    if any_filter:
        q = db.session.query(ServiceJob, Client).join(
            Client, ServiceJob.client_id == Client.id
        )

        if name:
            q = q.filter(Client.name.ilike(f"%{name}%"))
        if date_from:
            q = q.filter(ServiceJob.scheduled_date >= date_from)
        if date_to:
            q = q.filter(ServiceJob.scheduled_date <= date_to)
        if voiv:
            v = _needle_key(voiv)
            q = q.filter(_col_key(Client.voivodeship).like(f"%{v}%"))
        if county:
            c = _needle_key(county)
            q = q.filter(_col_key(Client.county).like(f"%{c}%"))

        q = q.order_by(ServiceJob.scheduled_date.desc().nullslast(), ServiceJob.id.desc())

        pagination = q.paginate(page=page, per_page=per_page, error_out=False)
        jobs = pagination.items

    regions = dynamic_voivodeships
    counties = (
        sorted(
            df_postal[df_postal["Województwo"] == voiv.title()]["Powiat"]
            .dropna()
            .unique()
            .tolist()
        )
        if voiv
        else []
    )

    other_args = {
        "client": name,
        "date_from": df_str,
        "date_to": dt_str,
        # zachowujemy obie nazwy, ale w szablonie używane jest "voivodeship"
        "region": voiv,
        "voivodeship": voiv,
        "county": county,
        "per_page": per_page,
    }

    return render_template(
        "zestawy_wpisy.html",
        service_set=service_set,
        jobs=jobs,  # lista [(ServiceJob, Client)] albo []
        pagination=pagination,
        # szablon iteruje po 'voivodeships' i używa name="voivodeship"
        voivodeships=regions,
        regions=regions,  # alias, gdyby był gdzieś użyty
        counties=counties,
        other_args=other_args,
    )

@zestawy_bp.route("/zestawy/nowy", methods=["GET", "POST"])
@login_required
def new_zestaw():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        dstr = (request.form.get("execution_date") or "").strip()

        if not name:
            flash("Podaj opis/nazwę zestawu.", "warning")
            return render_template(
                "new_zestaw.html", form={"name": name, "execution_date": dstr}
            )

        try:
            if dstr:
                exec_date = datetime.strptime(dstr, "%Y-%m-%d").date()
            else:
                exec_date = None
        except ValueError:
            flash("Nieprawidłowa data wykonania zestawu.", "warning")
            return render_template(
                "new_zestaw.html", form={"name": name, "execution_date": dstr}
            ), 400
        s = ServiceSet(name=name, execution_date=exec_date)
        db.session.add(s)
        db.session.commit()
        flash("✅ Zestaw utworzony.", "success")
        return redirect(url_for("zestawy.zestaw_wpisy", set_id=s.id))


    return render_template("new_zestaw.html", form={})

@zestawy_bp.route("/zestawy/<int:set_id>/edit", methods=["GET", "POST"])
@login_required
def edit_zestaw(set_id: int):
    service_set = db.get_or_404(ServiceSet, set_id)

    if request.method == "POST":
        # Parse everything before touching persistent ORM objects.
        def _pdate(name):
            val = (request.form.get(name) or "").strip()
            if val:
                return datetime.strptime(val, "%Y-%m-%d").date()
            return None

        try:
            date_from = _pdate("date_from")
            date_to = _pdate("date_to")
            ids = [int(x) for x in request.form.getlist("client")]
        except ValueError:
            return "Nieprawidłowa data lub identyfikator klienta.", 400

        service_set.starting_point_text = (
            request.form.get("starting_point_text") or ""
        ).strip() or None
        service_set.search_query = (request.form.get("search_query") or "").strip() or None
        service_set.search_date_from = date_from
        service_set.search_date_to = date_to
        service_set.clients = Client.query.filter(Client.id.in_(ids)).all() if ids else []

        db.session.commit()
        flash("✅ Zestaw zapisany.", "success")
        return redirect(url_for("zestawy.zestaw_wpisy", set_id=service_set.id))


    filtered_clients = list(service_set.clients)  # tu prosto: klienci przypięci do zestawu
    return render_template(
        "edit_zestaw.html",
        service_set=service_set,
        filtered_clients=filtered_clients,
        Equipment=Equipment,
        ServiceRecord=ServiceRecord,
    )

@zestawy_bp.route(
    "/zestawy/<int:set_id>/clients/<int:client_id>/remove",
    methods=["POST"],
)
@login_required
def remove_client_from_set(set_id: int, client_id: int):
    """
    Odpina klienta od wybranego zestawu.

    Nie usuwa klienta ani jego ServiceJob z bazy. Wszystkie wizyty tego
    klienta przypisane do wskazanego zestawu wracają do „nie przypisuj”:
      - set_id = NULL
      - kp_order = NULL

    Usuwany jest również wpis klienta z relacji ServiceSet.clients.
    """
    service_set = db.get_or_404(ServiceSet, set_id)
    client = db.get_or_404(Client, client_id)

    try:
        detached_jobs = ServiceJob.query.filter(
            ServiceJob.set_id == set_id,
            ServiceJob.client_id == client_id,
        ).update(
            {
                ServiceJob.set_id: None,
                ServiceJob.visit_scheduled: ServiceJob.completed.is_(True),
                ServiceJob.kp_order: None,
            },
            synchronize_session=False,
        )

        if client in service_set.clients:
            service_set.clients.remove(client)

        db.session.commit()

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Nie udało się odpiąć klienta ID=%s od zestawu ID=%s",
            client_id,
            set_id,
        )
        flash("❌ Nie udało się usunąć klienta z zestawu.", "danger")
        return redirect(url_for("zestawy.druk_kp", set_id=set_id))

    flash(
        f"✅ Usunięto klienta „{client.name or client.id}” z zestawu. "
        f"Odpięto wizyty: {detached_jobs}.",
        "success",
    )
    return redirect(url_for("zestawy.druk_kp", set_id=set_id))

@zestawy_bp.route("/zestawy/<int:set_id>/sort_drive", methods=["POST"])
@login_required
def sort_drive(set_id: int):
    s = db.get_or_404(ServiceSet, set_id)
    data = request.get_json(silent=True) or {}
    start = (data.get("start") or "").strip()
    if not start:
        return jsonify(ok=False, error="Brak punktu startowego."), 400

    from myapp.views.route_sort import sort_set_route

    return sort_set_route(s, data, start)

@zestawy_bp.route("/zestawy/<int:set_id>/complete", methods=["POST"])
@login_required
def complete_set(set_id: int):
    s = db.get_or_404(ServiceSet, set_id)
    s.is_complete = True
    db.session.commit()
    flash("✅ Zestaw przeniesiony do archiwum.", "success")
    return redirect(url_for("zestawy.zestawy"))

@zestawy_bp.route("/zestawy/<int:set_id>/remove-unfinished", methods=["POST"])
@login_required
def remove_unfinished_from_set(set_id: int):
    service_set = ServiceSet.query.filter_by(id=set_id).with_for_update().first_or_404()
    if service_set.is_complete:
        tab = "archiwalne"
    else:
        tab = "aktualne"
    try:
        unfinished = ServiceJob.query.filter(
            ServiceJob.set_id == set_id,
            ServiceJob.completed.is_not(True),
        )
        affected_clients = {
            row[0] for row in unfinished.with_entities(ServiceJob.client_id).all()
        }
        count = unfinished.update(
            {
                ServiceJob.set_id: None,
                ServiceJob.visit_scheduled: False,
                ServiceJob.kp_order: None,
            },
            synchronize_session=False,
        )
        remaining_clients = {
            row[0]
            for row in ServiceJob.query.filter(
                ServiceJob.set_id == set_id,
            )
            .with_entities(ServiceJob.client_id)
            .all()
        }
        for client in list(service_set.clients):
            if client.id in affected_clients and client.id not in remaining_clients:
                service_set.clients.remove(client)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Nie udało się odpiąć NZ od zestawu ID=%s", set_id)
        flash("Nie udało się usunąć NZ z zestawu.", "danger")
    else:
        flash(
            f"Usunięto z zestawu {count} niezakończonych wizyt. Przypisanie serwisu: brak.",
            "success",
        )
    return redirect(url_for("zestawy.zestawy", tab=tab))

@zestawy_bp.route("/zestawy/<int:set_id>/delete", methods=["POST"])
@login_required
def delete_set(set_id: int):
    """
    Usuwa zestaw, ale nie usuwa klientów ani wpisów serwisowych.

    Wszystkie ServiceJob należące do zestawu wracają do stanu
    „nie przypisuj”, czyli:
      - set_id = NULL
      - kp_order = NULL

    Czyszczona jest również relacja wiele-do-wielu service_set.clients.
    """
    service_set = db.get_or_404(ServiceSet, set_id)
    set_name = service_set.name

    try:
        client_count = len(service_set.clients)

        job_count = ServiceJob.query.filter(ServiceJob.set_id == set_id).update(
            {
                ServiceJob.set_id: None,
                ServiceJob.visit_scheduled: ServiceJob.completed.is_(True),
                ServiceJob.kp_order: None,
            },
            synchronize_session=False,
        )

        # Usuń wpisy z tabeli pośredniej set_clients.
        service_set.clients.clear()
        db.session.flush()

        # Usuń wyłącznie sam zestaw.
        db.session.delete(service_set)
        db.session.commit()

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Nie udało się usunąć zestawu ID=%s",
            set_id,
        )
        flash("❌ Nie udało się usunąć zestawu.", "danger")
        return redirect(request.referrer or url_for("zestawy.zestawy"))

    flash(
        f"🗑️ Usunięto zestaw „{set_name}”. "
        f"Odpięto {job_count} wizyt i {client_count} klientów.",
        "success",
    )
    return redirect(url_for("zestawy.zestawy", tab="aktualne"))

@zestawy_bp.route("/zestawy/<int:set_id>/reopen", methods=["POST"])
@login_required
def reopen_set(set_id: int):
    s = db.get_or_404(ServiceSet, set_id)
    s.is_complete = False
    db.session.commit()
    flash("↩️ Zestaw przywrócony do aktualnych.", "success")
    return redirect(request.referrer or url_for("zestawy.zestawy"))
