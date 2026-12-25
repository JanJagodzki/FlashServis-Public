from __future__ import annotations

from flask import jsonify, request
from flask_login import login_required
from myapp.models import Client, ServiceJob, db
from myapp.views.dashboard.blueprint import dashboard_bp
from myapp.views.dashboard.clients import _safe_url_for, _service_client_visible
from myapp.views.dashboard.coordinates import _related_clients, _root_client
from myapp.views.dashboard.filters import _parse_date
from sqlalchemy import or_

@dashboard_bp.route("/api/planner/client-latest")
@login_required
def api_planner_client_latest():
    try:
        client_id = int(request.args.get("client_id") or 0)
    except TypeError, ValueError:
        client_id = 0

    client = db.session.get(Client, client_id)
    if not client:
        return jsonify({"success": False, "error": "Klient nie istnieje."}), 404

    root = _root_client(client)
    if not _service_client_visible(client):
        return jsonify({"success": False, "error": "Klient jest nieaktywny."}), 404

    related_ids = {
        int(item.id) for item in _related_clients(root) if _service_client_visible(item)
    }
    job = (
        ServiceJob.query.filter(ServiceJob.client_id.in_(related_ids))
        .order_by(ServiceJob.scheduled_date.desc().nullslast(), ServiceJob.id.desc())
        .first()
    )
    if not job:
        return (
            jsonify({"success": False, "error": "Klient nie ma żadnego wpisu serwisowego."}),
            404,
        )

    preview_url = _safe_url_for("client.service_job_preview", job_id=job.id)
    if not preview_url:
        return jsonify({"success": False, "error": "Brak endpointu podglądu serwisu."}), 500

    return jsonify(
        {
            "success": True,
            "client_id": int(root.id),
            "client_name": root.name or client.name or "Klient",
            "job_id": int(job.id),
            "scheduled_date": (job.scheduled_date.isoformat() if job.scheduled_date else None),
            "preview_url": preview_url,
        }
    )

@dashboard_bp.route("/api/planner/add-to-set", methods=["POST"])
@login_required
def api_planner_add_to_set():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(success=False, error="Nieprawidłowe dane JSON."), 400

    # Validate filters before touching set memberships or jobs.
    parsed_dates = {}
    for key in ("date_from", "date_to"):
        raw = data.get(key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            parsed_dates[key] = None
            continue
        if isinstance(raw, str):
            value = _parse_date(raw)
        else:
            value = None
        if value is None:
            return jsonify(success=False, error=f"Nieprawidłowa data: {key}."), 400
        parsed_dates[key] = value
    date_from, date_to = parsed_dates["date_from"], parsed_dates["date_to"]
    if date_from is not None and date_to is not None and date_from > date_to:
        return jsonify(
            success=False, error="Data początkowa jest późniejsza niż końcowa."
        ), 400
    try:
        set_id = int(data.get("set_id") or 0)
    except TypeError, ValueError:
        return jsonify({"success": False, "error": "Nieprawidłowy zestaw."}), 400

    from myapp.utils.set_access import require_open_set

    service_set = require_open_set(set_id)

    client_ids = {
        int(value) for value in (data.get("client_ids") or []) if str(value).strip().isdigit()
    }
    job_ids = {
        int(value) for value in (data.get("job_ids") or []) if str(value).strip().isdigit()
    }
    if not client_ids:
        return jsonify({"success": False, "error": "Nie wybrano klientów."}), 400

    clients = [
        client
        for client in Client.query.filter(Client.id.in_(client_ids)).all()
        if _service_client_visible(client)
    ]
    if not clients:
        return jsonify({"success": False, "error": "Wybrani klienci są nieaktywni."}), 400

    existing_ids = {
        int(_root_client(client).id)
        for client in service_set.clients
        if _service_client_visible(client)
    }
    added_clients = 0

    source_ids: set[int] = set()
    for client in clients:
        root = _root_client(client)
        source_ids.update(
            int(item.id) for item in _related_clients(root) if _service_client_visible(item)
        )
        if int(root.id) not in existing_ids:
            service_set.clients.append(root)
            existing_ids.add(int(root.id))
            added_clients += 1

    jobs_query = ServiceJob.query.filter(
        ServiceJob.client_id.in_(source_ids),
        ServiceJob.completed.is_(False),
        or_(ServiceJob.set_id.is_(None), ServiceJob.set_id == service_set.id),
    )
    if job_ids:
        jobs_query = jobs_query.filter(ServiceJob.id.in_(job_ids))
    else:
        if date_from:
            jobs_query = jobs_query.filter(ServiceJob.scheduled_date >= date_from)
        if date_to:
            jobs_query = jobs_query.filter(ServiceJob.scheduled_date <= date_to)

    updated_jobs = 0
    for job in jobs_query.all():
        if job.set_id != service_set.id:
            job.set_id = service_set.id
            updated_jobs += 1

    db.session.commit()
    return jsonify(
        {
            "success": True,
            "added_clients": added_clients,
            "updated_jobs": updated_jobs,
        }
    )
