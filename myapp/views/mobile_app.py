"""Native Android API sharing the existing Flask session, tenant and database transaction."""

import hmac
import secrets
import math
from urllib.parse import urlencode

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    make_response,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, logout_user
from sqlalchemy import or_, func, case
from sqlalchemy.orm import joinedload

from myapp import db
from myapp.models import Client, ClientPhoto, Equipment, ServiceJob, ServiceSet

mobile_app_bp = Blueprint("mobile_app", __name__, url_prefix="/mobile")

@mobile_app_bp.before_request
def protect_api():
    if request.endpoint in ("mobile_app.auth_session", "mobile_app.login_api"):
        return
    if "/api/" in request.path:
        if not current_user.is_authenticated:
            return jsonify(error="Sesja wygasła. Zaloguj się ponownie."), 401
        if request.method != "GET":
            expected = session.get("_mobile_app_csrf", "")
            if not expected or not hmac.compare_digest(
                expected, request.headers.get("X-CSRF-Token", "")
            ):
                return jsonify(error="Sesja formularza wygasła. Odśwież ekran."), 403

@mobile_app_bp.after_request
def private_response(response):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@mobile_app_bp.get("/")
@login_required
def home():
    return auth_session()

@mobile_app_bp.get("/api/session")
def auth_session():
    from myapp.views.auth_routes import csrf_token

    if not current_user.is_authenticated:
        return jsonify(authenticated=False, login_token=csrf_token())
    from myapp.tenancy import tenant_schema

    tenant_schema()
    return jsonify(
        authenticated=True,
        username=current_user.username,
        csrf_token=session.setdefault("_mobile_app_csrf", secrets.token_urlsafe(32)),
    )

@mobile_app_bp.post("/api/login")
def login_api():
    # Reuse original login: same users, password validation, rate limit and tenant assignment.
    from myapp.views.auth_routes import login

    result = make_response(login())
    if current_user.is_authenticated:
        return auth_session()
    message = "Nieprawidłowy login lub hasło."
    if result.status_code == 429:
        message = "Zbyt wiele prób logowania. Spróbuj ponownie za 15 minut."
    elif result.status_code == 400:
        message = "Sesja logowania wygasła. Spróbuj ponownie."
    return jsonify(error=message), result.status_code if result.status_code >= 400 else 401

@mobile_app_bp.post("/api/logout")
def logout_api():
    logout_user()
    session.clear()
    return jsonify(success=True)

@mobile_app_bp.get("/api/jobs/<int:job_id>")
def job_detail(job_id):
    job = visible_jobs().filter(ServiceJob.id == job_id).first_or_404()
    result = job_json(job)
    result["lines"] = [
        dict(name=line.name, price=str(line.price or 0)) for line in job.service_lines
    ]
    return jsonify(result)

def paged(query, serialize):
    page = request.args.get("page", 1, type=int)
    if page < 1 or page > 100000:
        abort(400)
    rows = query.limit(31).offset((page - 1) * 30).all()
    return jsonify(items=[serialize(row) for row in rows[:30]], page=page, more=len(rows) > 30)

def client_json(client):
    coordinates = None
    try:
        latitude, longitude = map(float, (client.coordinates or "").split(","))
        if (
            math.isfinite(latitude)
            and math.isfinite(longitude)
            and -90 <= latitude <= 90
            and -180 <= longitude <= 180
        ):
            coordinates = dict(latitude=latitude, longitude=longitude)
    except ValueError, TypeError:
        pass
    return dict(
        id=client.id,
        name=client.name or "Bez nazwy",
        phone=client.phone or "",
        phones=[p for p in (client.phone, client.phone2, client.phone3) if p],
        coordinates=coordinates,
        can_navigate=bool(client.address and client.city),
        address=", ".join(filter(None, [client.address, client.postal_code, client.city])),
        description=client.description or "",
        status=client.status or "",
    )

def job_json(job):
    return dict(
        id=job.id,
        client=client_json(job.client),
        kp_id=job.id,
        kp_order=job.kp_order,
        set_id=job.set_id,
        equipment_id=job.equipment_id,
        equipment_type=job.equipment.eq_type or "" if job.equipment else "",
        equipment_notes=job.equipment.description or "" if job.equipment else "",
        equipment=job.equipment.name if job.equipment else "",
        service=job.service_desc.name if job.service_desc else "Serwis",
        date=job.scheduled_date.isoformat() if job.scheduled_date else "",
        time=job.start_time.strftime("%H:%M") if job.start_time else "",
        completed=bool(job.completed),
        cost=str(job.cost or "0.00"),
        notes=job.notes or "",
        details=url_for("client.mobile_service_job", job_id=job.id),
    )

def visible_jobs():
    return (
        ServiceJob.query.join(Client, ServiceJob.client_id == Client.id)
        .filter(Client.service_jobs_visible_clause())
        .options(
            joinedload(ServiceJob.client),
            joinedload(ServiceJob.equipment),
            joinedload(ServiceJob.service_desc),
        )
    )

def search_clients(query):
    for word in request.args.get("q", "").strip()[:160].split():
        term = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conditions = [
            col.ilike(term, escape="\\")
            for col in [
                Client.name,
                Client.phone,
                Client.phone2,
                Client.phone3,
                Client.address,
                Client.city,
            ]
        ]
        # Printed KP contains ID = ServiceJob.id; LP (kp_order) is only the order in a set.
        if word.isascii() and word.isdecimal() and len(word) <= 9:
            conditions.append(
                Client.id.in_(
                    db.session.query(ServiceJob.client_id).filter(ServiceJob.id == int(word))
                )
            )
        query = query.filter(or_(*conditions))
    return query

@mobile_app_bp.get("/api/sets")
def sets():
    page = request.args.get("page", 1, type=int)
    if page < 1 or page > 100000:
        abort(400)
    state = request.args.get("state", "all")
    query = ServiceSet.query
    for word in request.args.get("q", "").strip()[:160].split():
        term = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(ServiceSet.name.ilike(term, escape="\\"))
    if state == "open":
        query = query.filter(ServiceSet.is_complete.is_(False))
    elif state == "done":
        query = query.filter(ServiceSet.is_complete.is_(True))
    rows = (
        query.order_by(
            ServiceSet.is_complete.asc(),
            ServiceSet.execution_date.desc().nullslast(),
            ServiceSet.id.desc(),
        )
        .limit(31)
        .offset((page - 1) * 30)
        .all()
    )
    ids = [item.id for item in rows[:30]]
    stats = {}
    if ids:
        grouped = (
            db.session.query(
                ServiceJob.set_id,
                func.count(ServiceJob.id),
                func.sum(case((ServiceJob.completed.is_(True), 1), else_=0)),
                func.count(func.distinct(ServiceJob.client_id)),
            )
            .join(Client, Client.id == ServiceJob.client_id)
            .filter(ServiceJob.set_id.in_(ids), Client.service_jobs_visible_clause())
            .group_by(ServiceJob.set_id)
            .all()
        )
        stats = {row[0]: row[1:] for row in grouped}
    items = []
    for item in rows[:30]:
        total, done, clients_count = stats.get(item.id, (0, 0, 0))
        items.append(
            dict(
                id=item.id,
                name=item.name,
                date=item.execution_date.isoformat() if item.execution_date else "",
                completed=bool(item.is_complete),
                jobs_count=total,
                done_count=done,
                clients_count=clients_count,
            )
        )
    total_sets, open_sets = db.session.query(
        func.count(ServiceSet.id),
        func.sum(case((ServiceSet.is_complete.is_(False), 1), else_=0)),
    ).one()
    return jsonify(
        items=items,
        page=page,
        more=len(rows) > 30,
        summary=dict(total_sets=total_sets, open_sets=open_sets or 0),
    )

def ordered_set_jobs(set_id):
    return (
        visible_jobs()
        .filter(ServiceJob.set_id == set_id)
        .order_by(
            ServiceJob.kp_order.asc().nullslast(),
            ServiceJob.scheduled_date.asc(),
            Client.name.asc(),
            ServiceJob.id.asc(),
        )
    )

def maps_url(points, origin=None):
    values = dict(api=1, travelmode="driving", destination=points[-1])
    if origin:
        values["origin"] = origin
    if len(points) > 1:
        values["waypoints"] = "|".join(points[:-1])
    return "https://www.google.com/maps/dir/?" + urlencode(values)

def route_segments(points, origin=None):
    """At most 3 waypoints for mobile-browser fallback; keep order and repeated visits."""
    segments = []
    while points:
        chunk = []
        while points and len(chunk) < 4:
            candidate = chunk + [points[0]]
            if len(maps_url(candidate, origin)) > 2000:
                break
            chunk.append(points.pop(0))
        if not chunk:
            raise ValueError("Adres jest zbyt długi dla Google Maps.")
        segments.append(dict(url=maps_url(chunk, origin), stops=len(chunk)))
        origin = chunk[-1]
    return segments

@mobile_app_bp.get("/api/sets/<int:set_id>")
def set_detail(set_id):
    item = db.get_or_404(ServiceSet, set_id)
    return jsonify(
        id=item.id,
        name=item.name,
        start=item.starting_point_text or "",
        end=item.ending_point or "",
        **paged(ordered_set_jobs(set_id), job_json).get_json(),
    )

@mobile_app_bp.get("/api/sets/<int:set_id>/route")
def set_route(set_id):
    item = db.get_or_404(ServiceSet, set_id)
    jobs = ordered_set_jobs(set_id).filter(ServiceJob.completed.is_(False)).all()
    points, missing = [], []
    last_client = None
    for job in jobs:
        client = job.client
        if client.id == last_client:
            continue
        last_client = client.id
        address = client_json(client)["address"]
        if not client.address or not client.city:
            missing.append(client.name or str(client.id))
        else:
            points.append(address)
    if missing:
        return jsonify(
            error="Uzupełnij adresy przed otwarciem całej trasy: " + ", ".join(missing)
        ), 422
    if not points:
        return jsonify(error="Brak niezakończonych serwisów w tym zestawie."), 422
    end = (item.ending_point or "").strip()
    # Ending point in the existing model is free text, never silently assume a return trip.
    if end:
        points.append(end)
    try:
        return jsonify(segments=route_segments(points, item.starting_point_text or None))
    except ValueError as exc:
        return jsonify(error=str(exc)), 422

@mobile_app_bp.get("/api/clients")
def clients():
    query = search_clients(
        Client.query.filter(
            Client.service_jobs_visible_clause(),
            func.lower(func.trim(Client.status)) == "aktywny",
        )
    )
    return paged(query.order_by(Client.name.asc(), Client.id.asc()), client_json)

@mobile_app_bp.get("/api/clients/<int:client_id>")
def client_detail(client_id):
    client = Client.query.filter(
        Client.id == client_id, Client.service_jobs_visible_clause()
    ).first_or_404()
    return jsonify(
        client=client_json(client),
        **paged(
            visible_jobs()
            .filter(ServiceJob.client_id == client_id)
            .order_by(ServiceJob.scheduled_date.desc(), ServiceJob.id.desc()),
            job_json,
        ).get_json(),
    )

@mobile_app_bp.get("/api/clients/<int:client_id>/photos")
def client_photos(client_id):
    Client.query.filter(
        Client.id == client_id, Client.service_jobs_visible_clause()
    ).first_or_404()
    return paged(
        ClientPhoto.query.filter_by(client_id=client_id).order_by(
            ClientPhoto.uploaded_at.desc(), ClientPhoto.id.desc()
        ),
        lambda p: dict(
            id=p.id,
            url=url_for("client.client_photo_file", photo_id=p.id),
            date=p.uploaded_at.isoformat() if p.uploaded_at else "",
        ),
    )

@mobile_app_bp.get("/api/jobs")
def jobs():
    query = search_clients(visible_jobs())
    if request.args.get("status") != "all":
        query = query.filter(ServiceJob.completed.is_(False))
    return paged(
        query.order_by(
            ServiceJob.scheduled_date.asc(),
            ServiceJob.start_time.asc().nullslast(),
            ServiceJob.id.asc(),
        ),
        job_json,
    )

@mobile_app_bp.post("/api/jobs/<int:job_id>/complete")
def complete(job_id):
    from myapp.views.client_routes.mobile_actions import (
        _mark_mobile_job_completed,
        _ensure_next_service_job,
    )

    # Resolve visibility first; lock the equipment to serialize competing visits on it.
    candidate = visible_jobs().filter(ServiceJob.id == job_id).first_or_404()
    try:
        Equipment.query.filter_by(id=candidate.equipment_id).with_for_update().first()
        job = ServiceJob.query.filter_by(id=job_id).populate_existing().with_for_update().one()
        if job.completed:
            db.session.rollback()
            return jsonify(completed=True, message="Ten serwis był już zakończony.")
        _mark_mobile_job_completed(job)
        next_job, _ = _ensure_next_service_job(job)
        if next_job:
            next_date = next_job.scheduled_date.isoformat()
        else:
            next_date = None
        db.session.commit()
        return jsonify(
            completed=True,
            next_date=next_date,
            message="Serwis zakończony."
            + (
                " Kolejny termin: " + next_date + "."
                if next_date
                else " Brak kolejnego schematu."
            ),
        )
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Mobile completion failed for job %s", job_id)
        return jsonify(
            error="Nie udało się zapisać serwisu. Odśwież jego status przed ponowieniem."
        ), 503
