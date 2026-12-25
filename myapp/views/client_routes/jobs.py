from datetime import date
from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from myapp import db
from myapp.models import Client, ServiceJob, ServiceSet
from myapp.utils.postal_loader import df_postal, dynamic_voivodeships
from myapp.utils.set_access import require_open_set
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.payments import _register_payment_for_completed_job
from myapp.views.client_routes.queries import (
    _visible_service_job_or_404,
    _visible_service_jobs_query,
    filtered_service_jobs,
)

@client_bp.route("/service_jobs")
@login_required
def service_jobs():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)

    # nazwy POKRYWAJĄ się z formularzem w service_jobs.html
    name = (request.args.get("client") or "").strip()
    df_str = (request.args.get("date_from") or "").strip()
    dt_str = (request.args.get("date_to") or "").strip()
    voiv = (request.args.get("region") or "").strip()
    county = (request.args.get("county") or "").strip()

    try:
        q = filtered_service_jobs(name, df_str, dt_str, voiv, county)
    except ValueError:
        abort(400, description="Nieprawidłowa data filtrowania serwisów.")

    if name:
        # Po wyszukaniu klienta pokazuj najnowsze ServiceJoby jako pierwsze.
        q = q.order_by(
            ServiceJob.scheduled_date.desc().nullslast(),
            ServiceJob.id.desc(),
        )
    else:
        # Bez wyszukiwania zachowujemy dotychczasową kolejność listy.
        q = q.order_by(
            ServiceJob.scheduled_date.asc().nullslast(),
            ServiceJob.id.asc(),
        )

    pagination = q.paginate(page=page, per_page=per_page, error_out=False)
    jobs = pagination.items

    # LISTY do selectów (tak jak w real_clients)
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

    # żeby paginacja zachowywała filtry (w szablonie używasz other_args)
    other_args = {
        "client": name,
        "date_from": df_str,
        "date_to": dt_str,
        "region": voiv,
        "county": county,
        "per_page": per_page,
    }
    service_sets = (
        ServiceSet.query.filter(ServiceSet.is_complete.is_(False))
        .order_by(ServiceSet.execution_date.asc().nullslast(), ServiceSet.id.desc())
        .all()
    )
    all_sets = (
        ServiceSet.query.filter(ServiceSet.is_complete.is_(False))
        .order_by(ServiceSet.execution_date.desc().nullslast(), ServiceSet.id.desc())
        .all()
    )

    return render_template(
        "service_jobs.html",
        jobs=jobs,
        pagination=pagination,
        regions=regions,
        counties=counties,
        other_args=other_args,
        service_sets=service_sets,
        all_sets=all_sets,
    )

@client_bp.route("/toggle_service_job/<int:job_id>", methods=["POST"])
@login_required
def toggle_service_job(job_id: int):
    """
    Kolejkuje serwisy na podstawie ServiceDescription JEDNEGO urządzenia.
    • Zamyka bieżący ticket.
    • Wybiera następny schemat (po ID) przypisany do TEGO sprzętu.
    • Nowy termin = data zamkniętego ticketa + interwał następnego schematu.
    • Gwarantuje max 1 otwarty ticket na to urządzenie.
    """
    from sqlalchemy.orm import joinedload
    from dateutil.relativedelta import relativedelta
    from myapp.models import ServiceDescription, ServiceJob

    job = (
        _visible_service_jobs_query()
        .options(joinedload(ServiceJob.service_desc))
        .filter(ServiceJob.id == job_id)
        .first_or_404()
    )

    client_id = job.client_id
    equipment_id = job.equipment_id
    current_desc = job.service_desc  # schemat zamykanego ticketa

    was_completed = bool(job.completed)
    job.completed = True
    if not was_completed:
        _register_payment_for_completed_job(job.id)
    db.session.commit()

    schemats = (
        ServiceDescription.query.filter_by(equipment_id=equipment_id)
        .filter(ServiceDescription.interval.isnot(None))
        .order_by(ServiceDescription.id)
        .all()
    )
    if not schemats:
        return jsonify({"completed": True})

    # Samo zakończenie serwisu NIE zależy od zestawu, flagi „umówiony”
    # ani od tego, czy stary wpis ma jeszcze poprawnie przypięty schemat.
    if current_desc is None or current_desc not in schemats:
        return jsonify({"completed": True})

    idx = schemats.index(current_desc)
    next_desc = schemats[(idx + 1) % len(schemats)]


    if ServiceJob.query.filter_by(
        equipment_id=equipment_id,
        service_description_id=next_desc.id,
        completed=False,
    ).first():
        return jsonify({"completed": True})

    base_date = job.scheduled_date or date.today()
    next_date = base_date + relativedelta(months=next_desc.interval or 6)

    new_job = ServiceJob(
        client_id=client_id,
        equipment_id=equipment_id,
        service_description_id=next_desc.id,
        scheduled_date=next_date,
        completed=False,
    )
    db.session.add(new_job)
    db.session.commit()

    return jsonify({"completed": True})

@client_bp.route("/delete_service_job/<int:job_id>", methods=["POST"])
@login_required
def delete_service_job(job_id):
    job = _visible_service_job_or_404(job_id)
    db.session.delete(job)
    db.session.commit()
    flash("🗑️ Zadanie serwisowe zostało usunięte.", "success")
    return redirect(url_for("client.service_jobs"))

@client_bp.route("/service_jobs/completed")
@login_required
def service_jobs_completed():
    jobs = _visible_service_jobs_query().filter(ServiceJob.completed.is_(True)).all()
    regions = db.session.query(Client.voivodeship).distinct().all()
    statuses = ["planowany", "w trakcie", "zakończony"]
    groups = ["A", "B", "C"]

    other_args = request.args.to_dict()
    other_args.pop("page", None)
    other_args.pop("per_page", None)

    return render_template(
        "service_jobs.html",
        jobs=jobs,
        pagination=None,
        statuses=statuses,
        groups=groups,
        regions=[r[0] for r in regions],
        show_completed=True,
        other_args=other_args,  # ⬅️ DODANE
    )

@client_bp.route("/service_jobs/add_to_set", methods=["POST"])
@login_required
def service_jobs_add_to_set():
    from flask import request, jsonify
    from myapp.models import db, ServiceJob

    data = request.get_json(silent=True) or {}
    try:
        set_id = int(data.get("set_id") or 0)
    except TypeError, ValueError:
        return jsonify(success=False, error="Nieprawidłowy zestaw."), 400
    job_ids = [int(x) for x in (data.get("job_ids") or []) if str(x).isdigit()]

    if not set_id or not job_ids:
        return jsonify(success=False, error="Brak set_id lub job_ids"), 400

    require_open_set(set_id)

    jobs = _visible_service_jobs_query().filter(ServiceJob.id.in_(job_ids)).all()
    for job in jobs:
        job.set_id = set_id

    db.session.commit()
    return jsonify(success=True, updated=len(jobs))
