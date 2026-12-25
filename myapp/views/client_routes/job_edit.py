from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from flask import jsonify, request
from flask_login import login_required
from myapp import db
from myapp.models import ServiceDescription, ServiceJob, ServiceLine
from myapp.utils.set_access import require_open_set
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.payments import _register_payment_for_completed_job
from myapp.views.client_routes.queries import _visible_service_job_or_404

@client_bp.route("/service_jobs/<int:job_id>/update", methods=["POST"])
@login_required
def update_service_job(job_id):
    job = _visible_service_job_or_404(job_id)
    data = request.get_json()

    if not isinstance(data, dict):
        return jsonify(success=False, error="Invalid JSON."), 400

    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    parsed_lines = []
    total_cost = Decimal("0.00")
    max_amount = Decimal("99999999.99")

    if "service_lines" in data:
        try:
            if not isinstance(data["service_lines"], list):
                raise ValueError("Invalid service lines")

            for line in data["service_lines"]:
                if not isinstance(line, dict):
                    raise ValueError("Invalid service line")

                name = line.get("name") or ""

                if not isinstance(name, str):
                    raise ValueError("Invalid name")

                name = name.strip()

                if len(name) > 200:
                    raise ValueError("Name too long")

                raw_price = line.get("price")

                if raw_price is None or raw_price == "":
                    raw_price = 0

                if isinstance(raw_price, bool):
                    raise ValueError("Invalid price")

                price = Decimal(str(raw_price))

                if not price.is_finite():
                    raise ValueError("Invalid price")

                price = price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

                if abs(price) > max_amount:
                    raise ValueError("Price out of range")

                if name:
                    parsed_lines.append((name, price))
                    total_cost += price

            if abs(total_cost) > max_amount:
                raise ValueError("Total out of range")

        except ValueError, TypeError, InvalidOperation, OverflowError:
            return jsonify(
                success=False, error="Nieprawidlowe pozycje lub kwoty serwisowe."
            ), 400

    parsed_fields = {}

    try:
        for field, fmt in (
            ("scheduled_date", "%Y-%m-%d"),
            ("start_time", "%H:%M"),
            ("end_time", "%H:%M"),
        ):
            if field not in data:
                continue

            raw_value = str(data.get(field) or "").strip()

            if not raw_value:
                if field == "scheduled_date":
                    raise ValueError("Data serwisu jest wymagana.")
                parsed_fields[field] = None
                continue

            parsed = datetime.strptime(raw_value, fmt)
            parsed_fields[field] = (
                parsed.date() if field == "scheduled_date" else parsed.time()
            )

        if data.get("schedule_next_service"):
            desc_id = int(data.get("next_service_type"))
            interval = int(data.get("next_service_interval", 0))

            desc = db.session.get(ServiceDescription, desc_id)

            if desc is None or desc.equipment_id != job.equipment_id:
                return jsonify(success=False, error="Nieprawidlowy schemat urzadzenia."), 400

            if data.get("next_service_date"):
                next_date = datetime.strptime(data["next_service_date"], "%Y-%m-%d").date()
            else:
                base = parsed_fields.get("scheduled_date", job.scheduled_date) or date.today()

                next_date = base + relativedelta(months=interval)

            next_notes = data.get("next_service_notes", "")
            if not isinstance(next_notes, str):
                raise ValueError("Invalid notes")

            next_notes = next_notes.strip()
            next_price = float(desc.price or 0)

    except ValueError, TypeError, OverflowError:
        return jsonify(success=False, error="Nieprawidlowe dane serwisu."), 400

    # Validate before changing notes, service lines or creating the next visit.
    if "set_id" in data:
        raw = data.get("set_id")
        try:
            if raw is None or str(raw).strip().lower() in {"", "none", "null"}:
                target_id = None
            else:
                target_id = int(raw)
        except TypeError, ValueError:
            return jsonify(success=False, error="Nieprawidłowy zestaw."), 400
        if target_id is not None and target_id != job.set_id:
            require_open_set(target_id)

    if "notes" in data:
        job.notes = data["notes"]
    for field, value in parsed_fields.items():
        setattr(job, field, value)
    if "visit_scheduled" in data:
        job.visit_scheduled = bool(data["visit_scheduled"])
    if "service_completed" in data:
        was_completed = bool(job.completed)
        job.completed = bool(data["service_completed"])
        if job.completed and not was_completed:
            _register_payment_for_completed_job(job.id)

    if "service_lines" in data:
        ServiceLine.query.filter_by(job_id=job.id).delete()
        for name, price in parsed_lines:
            db.session.add(ServiceLine(job_id=job.id, name=name, price=price))
        job.cost = total_cost

    if data.get("schedule_next_service"):
        # 3a) Pobierz wybrany ServiceDescription
        new_job = ServiceJob(
            client_id=job.client_id,
            equipment_id=job.equipment_id,
            service_description_id=desc_id,
            scheduled_date=next_date,
            notes=next_notes,
            cost=next_price,
            completed=False,
        )
        db.session.add(new_job)
    if "set_id" in data:
        raw = data.get("set_id")

        # „Nie przypisuj” z frontendu może przyjść jako null/None albo pusty tekst.
        # W takim przypadku set_id ma zostać wyczyszczone.
        if raw is None or str(raw).strip().lower() in {"", "none", "null"}:
            set_id = None
        else:
            set_id = int(raw)

        # zapisuj zawsze, niezależnie od visit_scheduled
        job.set_id = set_id

    db.session.commit()
    return jsonify(success=True)
