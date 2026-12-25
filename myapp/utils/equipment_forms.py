"""Validation and non-destructive editing of equipment service schemas."""

from datetime import date
from decimal import Decimal, InvalidOperation
from myapp import db
from myapp.models import ServiceDescription, ServiceJob

def validate_equipment_form(form, names, prices, intervals):
    if not names or not (len(names) == len(prices) == len(intervals)):
        raise ValueError("Dodaj kompletne schematy: nazwę, cenę i częstotliwość.")
    for name, price, interval in zip(names, prices, intervals):
        if not str(name).strip() or len(str(name)) > 200:
            raise ValueError("Nazwa usługi musi mieć od 1 do 200 znaków.")
        try:
            amount = Decimal(price or "0")
            if not amount.is_finite() or not 0 <= amount <= Decimal("99999999.99"):
                raise ValueError()
            if interval and not 1 <= int(interval) <= 36:
                raise ValueError()
        except InvalidOperation, ValueError:
            raise ValueError("Podaj nieujemną cenę i częstotliwość od 1 do 36 miesięcy.")
    indices = form.getlist("plan_main_idx[]")
    dates = form.getlist("suggested_date[]")
    flags = form.getlist("plan_service[]")
    main_count = sum(not n.strip().lower().startswith("wymiana filtra") for n in names)
    try:
        parsed = [int(i) for i in indices]
        if (
            len(parsed) != len(dates)
            or len(parsed) != len(flags)
            or len(set(parsed)) != len(parsed)
        ):
            raise ValueError()
        if any(i < 0 or i >= main_count for i in parsed):
            raise ValueError()
        for value in dates:
            if value:
                date.fromisoformat(value)
    except ValueError, TypeError:
        raise ValueError(
            "Nieprawidłowy wybór schematów lub dat. Odśwież formularz i wybierz je ponownie."
        )
    return parsed

def update_descriptions(equipment, names, prices, intervals, ids):
    if len(ids) != len(names):
        raise ValueError("Odśwież formularz przed edycją urządzenia.")
    existing = {
        d.id: d for d in ServiceDescription.query.filter_by(equipment_id=equipment.id).all()
    }
    used = set()
    result = []
    for raw_id, name, price, interval in zip(ids, names, prices, intervals):
        if raw_id:
            try:
                key = int(raw_id)
                desc = existing[key]
            except ValueError, KeyError:
                raise ValueError("Schemat nie należy do tego urządzenia. Odśwież formularz.")
            if key in used:
                raise ValueError("Powtórzony identyfikator schematu.")
            used.add(key)
        else:
            desc = ServiceDescription(client_id=equipment.client_id, equipment_id=equipment.id)
            db.session.add(desc)
        desc.name = name.strip()
        desc.price = Decimal(price or "0")
        desc.interval = int(interval) if interval else None
        db.session.flush()
        result.append(desc.id)
    for key, desc in existing.items():
        if key in used:
            continue
        if ServiceJob.query.filter_by(service_description_id=key).first():
            raise ValueError(
                "Nie można usunąć schematu użytego w historii lub zaplanowanej wizycie."
            )
        db.session.delete(desc)
    return result
