from flask import jsonify, request
from flask_login import login_required
from myapp import db
from myapp.models import Client, ServiceJob
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.queries import _is_client_service_visible

@client_bp.route("/equipment/<int:eq_id>/history_json")
@login_required
def equipment_history_json(eq_id: int):
    """
    Zwraca historię serwisów danego URZĄDZENIA (najpierw najnowsze).
    Kolumny: name, visit (bool), price, notes.
    """
    from myapp.models import Equipment, ServiceJob

    eq = db.get_or_404(Equipment, eq_id)
    if not _is_client_service_visible(eq.client):
        return jsonify({"items": []})

    jobs = (
        ServiceJob.query.filter_by(equipment_id=eq.id)
        .order_by(ServiceJob.scheduled_date.desc(), ServiceJob.id.desc())
        .all()
    )

    items = []
    for j in jobs:
        # Nazwa = schemat jeśli jest; w przeciwnym razie pierwsza pozycja z linii
        if j.service_desc and j.service_desc.name:
            name = j.service_desc.name
        elif j.service_lines:
            name = j.service_lines[0].name
        else:
            name = ""
        items.append(
            {
                "id": j.id,
                "date": j.scheduled_date.isoformat() if j.scheduled_date else "",
                "name": name,
                "visit": bool(j.visit_scheduled),
                "price": float(j.cost or 0),
                "cost": float(j.cost or 0),
                "notes": j.notes or "",
            }
        )
    return jsonify({"items": items})

@client_bp.route("/equipment/<int:eq_id>/history_add", methods=["POST"])
@login_required
def equipment_history_add(eq_id: int):
    from myapp.models import Equipment, ServiceJob, ServiceLine, ServiceDescription
    from datetime import date, datetime
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    eq = db.get_or_404(Equipment, eq_id)
    if not _is_client_service_visible(eq.client):
        return jsonify({"ok": False, "error": "Klient jest nieaktywny."}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(ok=False, error="Nieprawidłowe dane JSON."), 400
    # cost is the current API field; price remains a legacy alias.
    raw_price = data.get("cost")
    if raw_price is None:
        raw_price = data.get("price")
    if raw_price is None or raw_price == "":
        raw_price = 0
    try:
        if isinstance(raw_price, bool):
            raise ValueError("Invalid price")
        price = Decimal(str(raw_price))
        if not price.is_finite():
            raise ValueError("Invalid price")
        price = price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(price) > Decimal("99999999.99"):
            raise ValueError("Price out of range")
    except ValueError, TypeError, InvalidOperation, OverflowError:
        return jsonify(ok=False, error="Nieprawidłowa kwota serwisu."), 400

    name = (data.get("name") or "").strip()
    visit = bool(data.get("visit"))
    notes = (data.get("notes") or "").strip()
    date_str = (data.get("date") or "").strip()

    # parsuj YYYY-MM-DD, w razie czego bierz dzisiaj
    try:
        if date_str:
            scheduled = datetime.strptime(date_str, "%Y-%m-%d").date()
        else:
            scheduled = date.today()
    except ValueError:
        scheduled = date.today()

    sd = ServiceDescription.query.filter_by(equipment_id=eq.id, name=name).first()

    job = ServiceJob(
        client_id=eq.client_id,
        equipment_id=eq.id,
        scheduled_date=scheduled,
        visit_scheduled=visit,
        completed=False,
        notes=notes,
        cost=price,
        service_description_id=sd.id if sd else None,
    )
    db.session.add(job)
    db.session.flush()

    if not sd and name:
        db.session.add(ServiceLine(job_id=job.id, name=name, price=price))

    db.session.commit()
    return jsonify({"ok": True, "job_id": job.id})

@client_bp.route("/client/<int:client_id>/history_json")
@login_required
def client_history_json(client_id: int):
    client = db.get_or_404(Client, client_id)
    if not _is_client_service_visible(client):
        return jsonify({"items": []})

    jobs = (
        ServiceJob.query.filter_by(client_id=client_id)
        .order_by(ServiceJob.scheduled_date.desc().nullslast(), ServiceJob.id.desc())
        .all()
    )
    items = []
    for j in jobs:
        if j.service_desc and j.service_desc.name:
            name = j.service_desc.name
        elif j.service_lines:
            name = j.service_lines[0].name
        else:
            name = ""
        items.append(
            {
                "id": j.id,
                "date": j.scheduled_date.isoformat() if j.scheduled_date else "",
                "name": name,
                "visit": bool(j.visit_scheduled),
                "cost": float(j.cost or 0),
                "notes": j.notes or "",
            }
        )
    return jsonify({"items": items})
