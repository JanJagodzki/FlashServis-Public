from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from flask import current_app, flash, redirect, request, url_for
from flask_login import login_required
from myapp import db
from myapp.models import ServiceDescription, ServiceJob
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.payments import _register_payment_for_completed_job
from myapp.views.client_routes.photos import _save_client_photo
from myapp.views.client_routes.queries import _visible_service_job_or_404

def _main_service_descriptions_for_job(job: ServiceJob):
    """Główne schematy serwisowe urządzenia, bez technicznych pozycji filtrów."""
    return (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .filter(ServiceDescription.interval.isnot(None))
        .order_by(ServiceDescription.id.asc())
        .all()
    )

def _next_main_service_description(job: ServiceJob):
    descriptions = [
        desc
        for desc in _main_service_descriptions_for_job(job)
        if not (desc.name or "").strip().lower().startswith("wymiana filtra")
    ]
    if not descriptions:
        return None

    current_id = job.service_description_id
    for index, desc in enumerate(descriptions):
        if desc.id == current_id:
            return descriptions[(index + 1) % len(descriptions)]

    # Fallback dla starych rekordów bez poprawnego service_description_id.
    return descriptions[0]

def _prefill_next_job_lines(new_job: ServiceJob, desc: ServiceDescription) -> None:
    """Tworzy ServiceLine tak samo jak przy normalnym planowaniu sprzętu."""
    from myapp.models import ServiceLine

    base_price = float(desc.price or 0)
    db.session.add(ServiceLine(job_id=new_job.id, name=desc.name, price=base_price))

    descriptions = (
        ServiceDescription.query.filter_by(equipment_id=new_job.equipment_id)
        .order_by(ServiceDescription.id.asc())
        .all()
    )

    after_parent = False
    total = base_price
    for item in descriptions:
        if item.id == desc.id:
            after_parent = True
            continue
        if not after_parent:
            continue
        if (item.name or "").strip().lower().startswith("wymiana filtra"):
            price = float(item.price or 0)
            db.session.add(ServiceLine(job_id=new_job.id, name=item.name, price=price))
            total += price
        else:
            break

    new_job.cost = total

def _ensure_next_service_job(job: ServiceJob, *, scheduled_date=None):
    """
    Tworzy kolejny główny serwis dla urządzenia.
    Jeśli istnieje już taki otwarty wpis, zwraca go i niczego nie duplikuje.
    """
    next_desc = _next_main_service_description(job)
    if next_desc is None:
        return None, False

    existing = (
        ServiceJob.query.filter_by(
            equipment_id=job.equipment_id,
            service_description_id=next_desc.id,
            completed=False,
        )
        .order_by(ServiceJob.id.asc())
        .first()
    )
    if existing:
        return existing, False

    if scheduled_date is None:
        base_date = job.scheduled_date or date.today()
        scheduled_date = base_date + relativedelta(months=(next_desc.interval or 6))

    new_job = ServiceJob(
        client_id=job.client_id,
        equipment_id=job.equipment_id,
        service_description_id=next_desc.id,
        scheduled_date=scheduled_date,
        notes=None,
        cost=float(next_desc.price or 0),
        completed=False,
    )
    db.session.add(new_job)
    db.session.flush()
    _prefill_next_job_lines(new_job, next_desc)
    return new_job, True

def _mark_mobile_job_completed(job: ServiceJob) -> bool:
    """Kończy serwis i rejestruje dla niego płatność."""
    was_completed = bool(job.completed)
    job.completed = True

    if not was_completed:
        _register_payment_for_completed_job(job.id)

    return not was_completed

def _parse_mobile_price(raw_value) -> float:
    text_value = str(raw_value or "").strip().replace(" ", "").replace(",", ".")
    import math

    value = float(text_value)

    if not math.isfinite(value):
        raise ValueError("Cena musi byc liczba skonczona.")

    if value < 0:
        raise ValueError("Cena nie może być ujemna.")
    return round(value, 2)

@client_bp.route("/service_jobs/<int:job_id>/mobile/complete-auto", methods=["POST"])
@login_required
def mobile_complete_auto(job_id: int):
    job = _visible_service_job_or_404(job_id)

    try:
        _mark_mobile_job_completed(job)
        next_job, created = _ensure_next_service_job(job)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Błąd automatycznego zakończenia ServiceJob %s", job.id)
        flash("Nie udało się zakończyć i zaplanować serwisu.", "danger")
        return redirect(url_for("client.mobile_service_job", job_id=job.id))

    if next_job:
        if created:
            flash(
                f"✅ Serwis zakończony. Następny zaplanowano na {next_job.scheduled_date:%d.%m.%Y}.",
                "success",
            )
        else:
            flash(
                f"✅ Serwis zakończony. Następny serwis już istnieje: {next_job.scheduled_date:%d.%m.%Y}.",
                "success",
            )
    else:
        flash("✅ Serwis zakończony. Brak kolejnego schematu do zaplanowania.", "warning")

    return redirect(url_for("client.mobile_service_job", job_id=job.id))

@client_bp.route("/service_jobs/<int:job_id>/mobile/complete-manual", methods=["POST"])
@login_required
def mobile_complete_manual(job_id: int):
    job = _visible_service_job_or_404(job_id)

    next_date_raw = (request.form.get("next_service_date") or "").strip()
    notes = (request.form.get("notes") or "").strip()
    price_raw = request.form.get("price")

    try:
        if not next_date_raw:
            raise ValueError("Wybierz datę następnego serwisu.")
        next_date = datetime.strptime(next_date_raw, "%Y-%m-%d").date()
        price = _parse_mobile_price(price_raw)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("client.mobile_service_job", job_id=job.id) + "#manual")

    try:
        job.notes = notes or None
        job.cost = price
        _mark_mobile_job_completed(job)
        next_job, created = _ensure_next_service_job(job, scheduled_date=next_date)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Błąd ręcznego zakończenia ServiceJob %s", job.id)
        flash("Nie udało się zapisać zmian serwisu.", "danger")
        return redirect(url_for("client.mobile_service_job", job_id=job.id) + "#manual")

    if next_job and not created and next_job.scheduled_date != next_date:
        flash(
            f"✅ Serwis zakończony. Istniejący następny wpis pozostawiono na {next_job.scheduled_date:%d.%m.%Y}, nie utworzono duplikatu.",
            "success",
        )
    elif next_job:
        flash(
            f"✅ Serwis zakończony. Następny termin: {next_job.scheduled_date:%d.%m.%Y}. Cena zapisana: {price:.2f} zł.",
            "success",
        )
    else:
        flash(
            "✅ Serwis zakończony i zapisano cenę/notatkę. Brak kolejnego schematu.", "warning"
        )

    return redirect(url_for("client.mobile_service_job", job_id=job.id))

@client_bp.route("/service_jobs/<int:job_id>/mobile/upload-photo", methods=["POST"])
@login_required
def mobile_upload_photo(job_id: int):
    job = _visible_service_job_or_404(job_id)

    try:
        _save_client_photo(job.client, request.files.get("file"))
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Błąd mobilnego uploadu zdjęcia dla ServiceJob %s", job.id
        )
        flash("Nie udało się zapisać zdjęcia.", "danger")
    else:
        flash("✅ Zdjęcie dodane do galerii klienta.", "success")

    return redirect(url_for("client.mobile_service_job", job_id=job.id) + "#photo")
