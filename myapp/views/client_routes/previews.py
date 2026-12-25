import re
from flask import render_template
from flask_login import login_required
from myapp.models import ServiceSet
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.queries import PL_FROM, PL_TO, _visible_service_job_or_404

def _kp_preview_key(value: str) -> str:
    value = str(value or "").strip().translate(str.maketrans(PL_FROM, PL_TO)).lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()

def _kp_preview_money(value) -> float:
    try:
        return round(float(value or 0), 2)
    except TypeError, ValueError:
        return 0.0

def _kp_preview_resolve_parent(job, descriptions):
    parent = job.service_desc
    if parent is None:
        return None

    if not _kp_preview_key(parent.name).startswith("wymiana filtra"):
        return parent

    previous_main = None
    for desc in descriptions:
        if desc.id == parent.id:
            break
        if not _kp_preview_key(desc.name).startswith("wymiana filtra"):
            previous_main = desc
    return previous_main or parent

def _kp_preview_main_schema(descriptions):
    wanted = {"serwis calkowity", "serwis dolny", "serwis gorny"}
    result = {}
    for desc in descriptions:
        key = _kp_preview_key(desc.name)
        if key in wanted and key not in result:
            result[key] = desc
    return result

def _kp_preview_schema_group_price(descriptions, main_schema, key: str) -> float:
    """
    Cena głównej usługi z AKTUALNEGO schematu urządzenia.

    Nowsze dane: cena siedzi bezpośrednio w "Serwis całkowity"/"Serwis dolny".
    Starsze importy: główny wiersz bywa równy 0, a cena jest w kolejnych
    "WYMIANA FILTRA ...". Wtedy sumujemy tylko te techniczne dzieci.
    """
    parent = main_schema.get(key)
    if parent is None:
        return 0.0

    direct = _kp_preview_money(parent.price)
    if direct > 0:
        return direct

    total = 0.0
    after_parent = False
    for desc in descriptions:
        if desc.id == parent.id:
            after_parent = True
            continue
        if not after_parent:
            continue

        if _kp_preview_key(desc.name).startswith("wymiana filtra"):
            total += _kp_preview_money(desc.price)
        else:
            break
    return round(total, 2)

def _kp_preview_current_type(job, descriptions) -> str:
    parent = _kp_preview_resolve_parent(job, descriptions)
    if parent:
        key = _kp_preview_key(parent.name)
    else:
        key = ""
    if key in {"serwis calkowity", "serwis dolny", "serwis gorny"}:
        return key

    # Fallback dla starszych ServiceJob bez poprawnego service_description_id.
    for line in job.service_lines or []:
        line_key = _kp_preview_key(line.name)
        if line_key in {"serwis calkowity", "serwis dolny", "serwis gorny"}:
            return line_key
    return key

def _kp_preview_is_six_month_cycle(job, main_schema) -> bool:
    """
    6-miesięczny cykl rozpoznajemy bez zgadywania z historii:
    urządzenie/schemat ma interwał 6 i w aktualnym schemacie istnieją
    jednocześnie "Serwis całkowity" oraz "Serwis dolny".
    """
    total_desc = main_schema.get("serwis calkowity")
    lower_desc = main_schema.get("serwis dolny")
    if total_desc is None or lower_desc is None:
        return False

    def as_int(value):
        try:
            return int(value)
        except TypeError, ValueError:
            return None

    eq_interval = as_int(getattr(getattr(job, "equipment", None), "service_interval", None))
    total_interval = as_int(getattr(total_desc, "interval", None))
    lower_interval = as_int(getattr(lower_desc, "interval", None))

    return eq_interval == 6 or (total_interval == 6 and lower_interval == 6)

def _kp_preview_old_group(job, descriptions):
    """
    Dokładnie stary automatyczny prefill: główny ServiceDescription +
    następujące po nim "WYMIANA FILTRA ...".
    Używamy go tylko do rozpoznania nietkniętych, technicznych ServiceLine.
    """
    parent = _kp_preview_resolve_parent(job, descriptions)
    if parent is None:
        return []

    group = [parent]
    after_parent = False
    for desc in descriptions:
        if desc.id == parent.id:
            after_parent = True
            continue
        if not after_parent:
            continue
        if _kp_preview_key(desc.name).startswith("wymiana filtra"):
            group.append(desc)
        else:
            break

    return [{"name": desc.name, "price": _kp_preview_money(desc.price)} for desc in group]

def _kp_preview_default_lines(job, descriptions):
    """
    Domyślne pozycje bieżącego KP na podstawie aktualnego schematu.

    Zasady:
      • cykl 6 miesięcy + bieżący "Serwis całkowity":
        Serwis dolny + Serwis górny,
        gdzie górny = całkowity - dolny;
      • bieżący "Serwis dolny": tylko Serwis dolny;
      • zwykły/total-only "Serwis całkowity": tylko Serwis całkowity;
      • pozostałe typy zachowują dotychczasową grupę schematu.
    """
    main_schema = _kp_preview_main_schema(descriptions)
    current_type = _kp_preview_current_type(job, descriptions)
    six_month = _kp_preview_is_six_month_cycle(job, main_schema)

    if current_type == "serwis calkowity" and six_month:
        total_price = _kp_preview_schema_group_price(
            descriptions, main_schema, "serwis calkowity"
        )
        lower_price = _kp_preview_schema_group_price(descriptions, main_schema, "serwis dolny")

        if total_price <= 0:
            total_price = _kp_preview_money(job.cost)

        upper_price = round(max(total_price - lower_price, 0.0), 2)
        return [
            {"name": "Serwis dolny", "price": round(lower_price, 2)},
            {"name": "Serwis górny", "price": upper_price},
        ]

    if current_type == "serwis dolny":
        price = _kp_preview_schema_group_price(descriptions, main_schema, "serwis dolny")
        if price <= 0:
            price = _kp_preview_money(job.service_desc.price if job.service_desc else job.cost)
        return [{"name": "Serwis dolny", "price": round(price, 2)}]

    if current_type == "serwis calkowity":
        price = _kp_preview_schema_group_price(descriptions, main_schema, "serwis calkowity")
        if price <= 0:
            price = _kp_preview_money(job.service_desc.price if job.service_desc else job.cost)
        return [{"name": "Serwis całkowity", "price": round(price, 2)}]

    if current_type == "serwis gorny":
        price = _kp_preview_schema_group_price(descriptions, main_schema, "serwis gorny")
        if price <= 0 and six_month:
            total_price = _kp_preview_schema_group_price(
                descriptions, main_schema, "serwis calkowity"
            )
            lower_price = _kp_preview_schema_group_price(
                descriptions, main_schema, "serwis dolny"
            )
            price = max(total_price - lower_price, 0.0)
        if price <= 0:
            price = _kp_preview_money(job.service_desc.price if job.service_desc else job.cost)
        return [{"name": "Serwis górny", "price": round(price, 2)}]

    return _kp_preview_old_group(job, descriptions)

@client_bp.route("/service_jobs/<int:job_id>/preview")
@login_required
def service_job_preview(job_id):
    # FLASH_SERVIS_KP_FINAL_20261009: nazwa usługi zastępczej.

    # FLASH_SERVIS_QR_ONLY_20261009: przycisk Podgląd zawsze otwiera dotychczasowy widok.
    from myapp.models import ServiceDescription

    job = _visible_service_job_or_404(job_id)

    descs = (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .order_by(ServiceDescription.id)
        .all()
    )

    # FLASH_SERVIS_20261009: stare zlecenie może nie mieć już swojego schematu.
    # Nie przypisujemy mu automatycznie pierwszego, innego schematu urządzenia.
    parent = job.service_desc
    if parent is not None and parent.equipment_id != job.equipment_id:
        parent = None

    def is_filter(description):
        return (description.name or "").strip().casefold().startswith("wymiana filtra")

    if parent is not None and is_filter(parent):
        for description in reversed(descs):
            if description.id < parent.id and not is_filter(description):
                parent = description
                break

    group = []
    if parent is not None:
        group.append(parent)
        after_parent = False
        for description in descs:
            if description.id == parent.id:
                after_parent = True
                continue
            if not after_parent:
                continue
            if is_filter(description):
                group.append(description)
            else:
                break

    # Zachowaj indywidualnie zapisane pozycje i koszt starego zlecenia.
    if job.service_lines:
        preview_service_lines = [
            {
                "name": "Serwis całkowity"
                if (line.name or "").strip().casefold()
                in ("serwis (brak przypisanego schematu)", "brak przypisanego schematu")
                else line.name,
                "price": line.price,
            }
            for line in job.service_lines
        ]
    elif group:
        preview_service_lines = group
    else:
        preview_service_lines = [
            {
                "name": "Serwis całkowity",
                "price": job.cost or 0,
            }
        ]

    next_service_descriptions = [description for description in descs if description.interval]
    all_sets = (
        ServiceSet.query.filter(ServiceSet.is_complete.is_(False))
        .order_by(ServiceSet.execution_date.desc().nullslast(), ServiceSet.name)
        .all()
    )
    return render_template(
        "service_job_preview.html",
        job=job,
        service_descriptions=group,
        all_sets=all_sets,
        descs=descs,
        parent=parent,
        preview_service_lines=preview_service_lines,
        next_service_descriptions=next_service_descriptions,
    )

@client_bp.route("/service_jobs/<int:job_id>/kp_modal")
@login_required
def kp_modal(job_id: int):
    from myapp.models import ServiceDescription

    job = _visible_service_job_or_404(job_id)

    descs = (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .order_by(ServiceDescription.id)
        .all()
    )

    # Ten sam mechanizm co w dużym podglądzie:
    # ServiceDescription = schemat urządzenia (nie ruszamy),
    # ServiceLine = pozycje konkretnego KP.
    # GET is read-only: never regenerate or persist lines while viewing KP.

    lines = [
        {
            "name": line.name,
            "price": float(line.price or 0),
        }
        for line in (job.service_lines or [])
        if str(line.name or "").strip()
    ]

    if not lines:
        if job.completed:
            lines = [{"name": "Serwis całkowity", "price": float(job.cost or 0)}]
        else:
            lines = _kp_preview_default_lines(job, descs)
    return render_template("kp_modal.html", job=job, lines=lines)
