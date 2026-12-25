from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from myapp import db
from myapp.models import ClientPhoto, ServiceDescription, ServiceJob
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.photos import _client_photo_folder
from myapp.views.client_routes.queries import _visible_service_job_or_404

def _mobile_service_today():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Europe/Warsaw")).date()

def _mobile_service_lines(job, selected=None):
    from decimal import Decimal

    if selected is None and job.service_lines:
        return [
            {
                "name": "Serwis całkowity"
                if (line.name or "").strip().casefold()
                in ("serwis (brak przypisanego schematu)", "brak przypisanego schematu")
                else line.name,
                "price": line.price or Decimal("0"),
            }
            for line in job.service_lines
        ]
    parent = selected or job.service_desc
    descriptions = (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .order_by(ServiceDescription.id)
        .all()
    )
    if parent is not None and (parent.name or "").strip().casefold().startswith(
        "wymiana filtra"
    ):
        for description in reversed(descriptions):
            if description.id < parent.id and not (
                description.name or ""
            ).strip().casefold().startswith("wymiana filtra"):
                parent = description
                break
    if parent is not None and parent.equipment_id == job.equipment_id:
        group = [parent]
        after = False
        for description in descriptions:
            if description.id == parent.id:
                after = True
                continue
            if after:
                if (
                    not (description.name or "")
                    .strip()
                    .casefold()
                    .startswith("wymiana filtra")
                ):
                    break
                group.append(description)
        return [
            {
                "name": description.name or "Serwis całkowity",
                "price": description.price or Decimal("0"),
            }
            for description in group
        ]
    return [{"name": "Serwis całkowity", "price": job.cost or Decimal("0")}]

def _mobile_service_render(job, error=None, form_data=None, status=200):
    import secrets
    from flask import session
    from dateutil.relativedelta import relativedelta
    from datetime import date, timedelta

    token = session.get("_mobile_service_token")
    if not token:
        token = session["_mobile_service_token"] = secrets.token_urlsafe(32)
    descriptions = (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .order_by(ServiceDescription.id)
        .all()
    )
    options = []
    for description in descriptions:
        if not (description.name or "").strip().casefold().startswith("wymiana filtra"):
            lines = _mobile_service_lines(job, description)
            options.append(
                {
                    "id": description.id,
                    "name": description.name or "Serwis całkowity",
                    "interval": description.interval or 6,
                    "price": sum(line["price"] for line in lines),
                }
            )
    interval = (
        getattr(job.service_desc, "interval", None)
        or getattr(job.equipment, "service_interval", None)
        or 6
    )
    if 1 <= interval <= 36:
        interval = interval
    else:
        interval = 6
    today = _mobile_service_today()
    base = max(job.scheduled_date or today, today)
    try:
        next_date = base + relativedelta(months=interval)
    except ValueError, OverflowError:
        next_date = date.max
    minimum = job.scheduled_date or today
    if minimum < date.max:
        minimum = minimum + timedelta(days=1)
    else:
        minimum = date.max
    prefix = f"servicejob-{job.id}-"
    photos = (
        ClientPhoto.query.filter_by(client_id=job.client_id)
        .filter(ClientPhoto.filename.like(prefix + "%"))
        .order_by(ClientPhoto.uploaded_at.desc(), ClientPhoto.id.desc())
        .all()
    )
    import re

    phone = re.sub(r"[^+0-9]", "", getattr(job.client, "phone", "") or "")
    return render_template(
        "mobile_service_job.html",
        job=job,
        service_lines=_mobile_service_lines(job),
        service_options=options,
        photos=photos,
        mobile_token=token,
        default_interval=interval,
        default_next_date=next_date.isoformat(),
        plan_base_date=base.isoformat(),
        today=today.isoformat(),
        phone=phone,
        plan_min_date=max(today, minimum).isoformat(),
        error=error,
        form_data=form_data or {},
    ), status

@client_bp.route("/service_jobs/<int:job_id>/mobile", methods=["GET", "POST"])
@login_required
def mobile_service_job(job_id):
    import hmac
    import re
    import secrets
    from pathlib import Path
    from datetime import date, datetime
    from decimal import Decimal
    from zoneinfo import ZoneInfo
    from flask import session, current_app
    from flask_login import current_user
    from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
    from myapp.models import ServiceLine

    job = _visible_service_job_or_404(job_id)
    if request.method == "GET":
        return _mobile_service_render(job)
    ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    data = {}
    action = ""
    saved_path = None

    def failure(message, status=400):
        db.session.rollback()
        if ajax:
            return jsonify(success=False, message=message), status
        return _mobile_service_render(job, error=message, form_data=data, status=status)

    def success(message, anchor):
        flash(message, "success")
        destination = url_for("client.mobile_service_job", job_id=job.id) + "#" + anchor
        if ajax:
            return jsonify(success=True, redirect=destination, message=message)
        return redirect(destination, code=303)

    try:
        data = request.form.to_dict()
        action = data.get("action", "")
        expected = session.get("_mobile_service_token", "")
        supplied = data.get("mobile_token", "")
        if not expected or not hmac.compare_digest(str(expected), str(supplied)):
            return failure("Sesja formularza wygasła. Odśwież stronę i spróbuj ponownie.", 403)
        # Serializuj dopisywanie uwag i planowanie, by podwójny klik nie tworzył dwóch terminów.
        job = (
            ServiceJob.query.filter_by(id=job.id).populate_existing().with_for_update().first()
        )
        if action == "note":
            comment = (data.get("comment") or "").strip()
            if not comment:
                return failure("Napisz komentarz przed zapisaniem.")
            if len(comment) > 4000:
                return failure("Komentarz może mieć najwyżej 4000 znaków.")
            stamp = datetime.now(ZoneInfo("Europe/Warsaw")).strftime("%d.%m.%Y %H:%M")
            author = str(getattr(current_user, "username", "") or "Serwisant")
            addition = f"[{stamp} · {author}]\n{comment}"
            job.notes = ((job.notes or "").rstrip() + "\n\n" + addition).lstrip()
            db.session.commit()
            return success("Komentarz zapisany.", "comments")

        if action == "plan":
            raw_date = (data.get("next_date") or "").strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
                return failure("Wybierz poprawną datę kolejnego serwisu.")
            try:
                next_date = date.fromisoformat(raw_date)
            except ValueError:
                return failure("Wybierz poprawną datę kolejnego serwisu.")
            if next_date < _mobile_service_today() or (
                job.scheduled_date and next_date <= job.scheduled_date
            ):
                return failure(
                    "Wybierz termin po bieżącym serwisie, który nie jest w przeszłości."
                )
            notes = (data.get("next_notes") or "").strip()
            if len(notes) > 4000:
                return failure("Uwagi do nowego serwisu mogą mieć najwyżej 4000 znaków.")
            selected = None
            raw_id = (data.get("service_type") or "").strip()
            if raw_id:
                if (
                    not raw_id.isascii()
                    or not raw_id.isdecimal()
                    or len(raw_id) > 10
                    or int(raw_id) > 2147483647
                ):
                    return failure("Wybierz usługę z listy.")
                selected = ServiceDescription.query.filter_by(
                    id=int(raw_id), equipment_id=job.equipment_id
                ).first()
                if selected is None or (selected.name or "").strip().casefold().startswith(
                    "wymiana filtra"
                ):
                    return failure(
                        "Wybrana usługa nie należy do tego urządzenia. Wybierz ją ponownie."
                    )
            lines = _mobile_service_lines(job, selected)
            description_id = (
                selected.id
                if selected
                else (
                    job.service_desc.id
                    if job.service_desc and job.service_desc.equipment_id == job.equipment_id
                    else None
                )
            )
            existing = ServiceJob.query.filter_by(
                client_id=job.client_id,
                equipment_id=job.equipment_id,
                service_description_id=description_id,
                scheduled_date=next_date,
                completed=False,
            ).first()
            if existing:
                db.session.rollback()
                return success(
                    "Serwis na ten dzień jest już zaplanowany. Nie dodano drugiego wpisu.",
                    "plan",
                )
            if selected:
                total = sum((Decimal(str(line["price"])) for line in lines), Decimal("0"))
            else:
                total = job.cost or Decimal("0")
            new_job = ServiceJob(
                client_id=job.client_id,
                equipment_id=job.equipment_id,
                service_description_id=description_id,
                scheduled_date=next_date,
                notes=notes or None,
                cost=total,
                completed=False,
                visit_scheduled=False,
            )
            db.session.add(new_job)
            db.session.flush()
            for line in lines:
                db.session.add(
                    ServiceLine(job_id=new_job.id, name=line["name"], price=line["price"])
                )
            db.session.commit()
            return success(
                "Kolejny serwis zaplanowany na " + next_date.strftime("%d.%m.%Y") + ".", "plan"
            )

        if action == "photo":
            from io import BytesIO
            from PIL import Image, ImageOps, UnidentifiedImageError

            upload = request.files.get("photo")
            if not upload or not upload.filename:
                return failure("Najpierw zrób zdjęcie albo wybierz je z galerii.")
            raw = upload.stream.read(15 * 1024 * 1024 + 1)
            if len(raw) > 15 * 1024 * 1024:
                return failure("Zdjęcie jest za duże. Wybierz plik do 15 MB.")
            try:
                image = Image.open(BytesIO(raw))
                if image.format not in ("JPEG", "PNG", "WEBP"):
                    return failure(
                        "Nie można odczytać tego formatu. Wybierz zdjęcie JPG, PNG lub WEBP."
                    )
                if image.width * image.height > 60_000_000:
                    return failure(
                        "Zdjęcie ma zbyt dużą rozdzielczość. Wybierz mniejsze zdjęcie."
                    )
                image = ImageOps.exif_transpose(image)
                image.thumbnail((2000, 2000))
                if image.mode in ("RGBA", "LA") or (
                    image.mode == "P" and "transparency" in image.info
                ):
                    rgba = image.convert("RGBA")
                    background = Image.new("RGB", rgba.size, "white")
                    background.paste(rgba, mask=rgba.getchannel("A"))
                    image = background
                else:
                    image = image.convert("RGB")
                encoded = BytesIO()
                image.save(encoded, format="JPEG", quality=85, optimize=True)
            except UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError:
                return failure(
                    "Nie udało się odczytać zdjęcia. Wybierz inny plik albo zrób zdjęcie ponownie."
                )
            filename = f"servicejob-{job.id}-{secrets.token_hex(12)}.jpg"
            folder = Path(_client_photo_folder(job.client_id))
            folder.mkdir(parents=True, exist_ok=True)
            saved_path = folder / filename
            with saved_path.open("xb") as output:
                output.write(encoded.getvalue())
            db.session.add(ClientPhoto(client_id=job.client_id, filename=filename))
            db.session.commit()
            return success("Zdjęcie dodane do tej wizyty i galerii klienta.", "photos")
        return failure("Wybierz zdjęcie, komentarz albo planowanie serwisu.")
    except RequestEntityTooLarge:
        db.session.rollback()
        return failure("Zdjęcie jest za duże. Spróbuj ponownie z mniejszym plikiem.", 413)
    except HTTPException:
        raise
    except Exception:
        db.session.rollback()
        if saved_path is not None:
            try:
                saved_path.unlink(missing_ok=True)
            except OSError:
                current_app.logger.exception(
                    "Nie udało się usunąć niezapisanego zdjęcia %s", saved_path.name
                )
        current_app.logger.exception("Nieudany zapis mobilny zlecenia %s (%s)", job_id, action)
        return failure("Nie udało się zapisać zmian. Spróbuj ponownie.", 503)
