import re
from decimal import Decimal, ROUND_HALF_UP
from myapp.models import ServiceDescription
from myapp.views.zestawy_routes.sets import PL_FROM, PL_TO
from types import SimpleNamespace

def _kp_normalize_service_name(value: str) -> str:
    """Normalizacja nazwy usługi do porównań."""
    value = str(value or "").strip().translate(str.maketrans(PL_FROM, PL_TO)).lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()

def _kp_decimal(value) -> Decimal:
    try:
        return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0.00")

def _kp_descriptions(job):
    if not getattr(job, "equipment_id", None):
        return []
    return (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .order_by(ServiceDescription.id.asc())
        .all()
    )

def _kp_resolve_parent(job, descriptions):
    parent = getattr(job, "service_desc", None)
    if parent is None:
        return None

    if not _kp_normalize_service_name(parent.name).startswith("wymiana filtra"):
        return parent

    previous_main = None
    for desc in descriptions:
        if desc.id == parent.id:
            break
        if not _kp_normalize_service_name(desc.name).startswith("wymiana filtra"):
            previous_main = desc
    return previous_main or parent

def _kp_main_schema(descriptions):
    wanted = {"serwis calkowity", "serwis dolny", "serwis gorny"}
    result = {}
    for desc in descriptions:
        key = _kp_normalize_service_name(desc.name)
        if key in wanted and key not in result:
            result[key] = desc
    return result

def _kp_schema_group_price(descriptions, main_schema, key: str) -> Decimal:
    """
    Efektywna cena pozycji głównej z AKTUALNEGO schematu urządzenia.

    Jeżeli cena główna > 0, jest ceną docelową.
    Jeżeli wynosi 0 (stare importy), sumujemy następujące po niej
    techniczne pozycje "WYMIANA FILTRA ..." do następnego głównego schematu.
    """
    parent = main_schema.get(key)
    if parent is None:
        return Decimal("0.00")

    direct = _kp_decimal(parent.price)
    if direct > 0:
        return direct

    total = Decimal("0.00")
    after_parent = False
    for desc in descriptions:
        if desc.id == parent.id:
            after_parent = True
            continue
        if not after_parent:
            continue

        if _kp_normalize_service_name(desc.name).startswith("wymiana filtra"):
            total += _kp_decimal(desc.price)
        else:
            break

    return _kp_decimal(total)

def _kp_current_type(job, descriptions) -> str:
    parent = _kp_resolve_parent(job, descriptions)
    if parent:
        key = _kp_normalize_service_name(parent.name)
    else:
        key = ""
    if key in {"serwis calkowity", "serwis dolny", "serwis gorny"}:
        return key

    # Fallback dla starszych wpisów bez poprawnego service_description_id.
    for line in getattr(job, "service_lines", None) or []:
        line_key = _kp_normalize_service_name(line.name)
        if line_key in {"serwis calkowity", "serwis dolny", "serwis gorny"}:
            return line_key

    return key

def _kp_is_six_month_cycle(job, main_schema) -> bool:
    """
    6-miesięczny cykl rozpoznajemy po aktualnym schemacie, a nie po przypadkowej
    historii. W schemacie muszą istnieć jednocześnie Serwis całkowity i dolny.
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

def _kp_old_autofill_group(job, descriptions):
    """
    Stary automatyczny prefill ServiceLine:
    główny ServiceDescription + kolejne "WYMIANA FILTRA ...".
    Tylko ten nietknięty wzorzec wolno automatycznie przemodelować.
    """
    parent = _kp_resolve_parent(job, descriptions)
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
        if _kp_normalize_service_name(desc.name).startswith("wymiana filtra"):
            group.append(desc)
        else:
            break

    return [SimpleNamespace(name=desc.name, price=_kp_decimal(desc.price)) for desc in group]

def _kp_business_default_lines(job, descriptions):
    """
    Domyślna zawartość KP, kiedy użytkownik NIE zmienił ręcznie pozycji.

    Najważniejsze reguły:
      1. cykl 6 miesięcy + bieżący Serwis całkowity:
         Serwis dolny + Serwis górny,
         górny = cena całkowitego - cena dolnego;
      2. bieżący Serwis dolny: tylko dolny;
      3. total-only: tylko Serwis całkowity;
      4. inne typy: dotychczasowa grupa schematu.
    """
    main_schema = _kp_main_schema(descriptions)
    current_type = _kp_current_type(job, descriptions)
    six_month = _kp_is_six_month_cycle(job, main_schema)

    if current_type == "serwis calkowity" and six_month:
        total_price = _kp_schema_group_price(descriptions, main_schema, "serwis calkowity")
        lower_price = _kp_schema_group_price(descriptions, main_schema, "serwis dolny")

        if total_price <= 0:
            total_price = _kp_decimal(getattr(job, "cost", 0))

        upper_price = total_price - lower_price
        if upper_price < 0:
            upper_price = Decimal("0.00")

        return [
            SimpleNamespace(name="Serwis dolny", price=_kp_decimal(lower_price)),
            SimpleNamespace(name="Serwis górny", price=_kp_decimal(upper_price)),
        ]

    if current_type == "serwis dolny":
        price = _kp_schema_group_price(descriptions, main_schema, "serwis dolny")
        if price <= 0:
            desc = getattr(job, "service_desc", None)
            price = _kp_decimal(getattr(desc, "price", 0) if desc else getattr(job, "cost", 0))
        return [SimpleNamespace(name="Serwis dolny", price=_kp_decimal(price))]

    if current_type == "serwis calkowity":
        price = _kp_schema_group_price(descriptions, main_schema, "serwis calkowity")
        if price <= 0:
            desc = getattr(job, "service_desc", None)
            price = _kp_decimal(getattr(desc, "price", 0) if desc else getattr(job, "cost", 0))
        return [SimpleNamespace(name="Serwis całkowity", price=_kp_decimal(price))]

    if current_type == "serwis gorny":
        price = _kp_schema_group_price(descriptions, main_schema, "serwis gorny")
        if price <= 0 and six_month:
            total_price = _kp_schema_group_price(descriptions, main_schema, "serwis calkowity")
            lower_price = _kp_schema_group_price(descriptions, main_schema, "serwis dolny")
            price = max(total_price - lower_price, Decimal("0.00"))
        if price <= 0:
            desc = getattr(job, "service_desc", None)
            price = _kp_decimal(getattr(desc, "price", 0) if desc else getattr(job, "cost", 0))
        return [SimpleNamespace(name="Serwis górny", price=_kp_decimal(price))]

    old_group = _kp_old_autofill_group(job, descriptions)
    if old_group:
        return old_group

    desc = getattr(job, "service_desc", None)
    if desc is not None and str(desc.name or "").strip():
        return [
            SimpleNamespace(
                name=desc.name,
                price=_kp_decimal(
                    desc.price if desc.price is not None else getattr(job, "cost", 0)
                ),
            )
        ]

    return []

def _kp_saved_lines(job):
    """
    Pozycje zapisane przez użytkownika w "Schemat serwisowy" podglądu.
    Nie filtrujemy ceny 0, jeśli użytkownik wpisał pozycję, trafia ona do KP.
    """
    return [
        SimpleNamespace(
            name=str(line.name or "").strip(),
            price=_kp_decimal(line.price),
        )
        for line in (getattr(job, "service_lines", None) or [])
        if str(line.name or "").strip()
    ]

def _kp_lines_equal(a, b) -> bool:
    return _kp_normalize_service_name(a.name) == _kp_normalize_service_name(
        b.name
    ) and _kp_decimal(a.price) == _kp_decimal(b.price)

def _kp_document_for_current_job(job):
    """
    ŹRÓDŁO PRAWDY DLA PDF:

    • Jeżeli użytkownik zmienił/dodał pozycje w "Schemat serwisowy" podglądu,
      zapisane ServiceLine lecą do KP 1:1, z tymi samymi nazwami i cenami.
    • Nie nadpisujemy ServiceDescription.
    • Automatyczna reguła 6-miesięczna działa tylko dla nietkniętego,
      starego automatycznego prefillu albo gdy ServiceLine jeszcze nie istnieją.
    • Dodatkowe pozycje dopisane po starym automatycznym prefiksie są zachowane.
    """
    descriptions = _kp_descriptions(job)
    saved = _kp_saved_lines(job)
    defaults = _kp_business_default_lines(job, descriptions)
    old_group = _kp_old_autofill_group(job, descriptions)

    lines = None

    if saved:
        # Rozpoznaj WYŁĄCZNIE nietknięty stary automatyczny prefiks.
        # Jeżeli użytkownik zmienił choć jedną nazwę/cenę, saved wygrywa 1:1.
        if old_group and len(saved) >= len(old_group):
            prefix_matches = all(
                _kp_lines_equal(saved[index], expected)
                for index, expected in enumerate(old_group)
            )
            if prefix_matches:
                extras = saved[len(old_group) :]
                lines = list(defaults) + list(extras)

        if lines is None:
            lines = saved
    else:
        lines = defaults

    # Na wydruku KP NIE pokazujemy żadnej pozycji o wartości 0,00 PLN.
    # Dotyczy to zarówno pozycji automatycznych ze schematu, jak i ręcznie
    # zapisanych ServiceLine. Sama pozycja nadal może istnieć w schemacie / bazie.
    lines = [
        line for line in lines if _kp_decimal(getattr(line, "price", 0)) != Decimal("0.00")
    ]

    total = sum((_kp_decimal(line.price) for line in lines), Decimal("0.00"))
    return lines, _kp_decimal(total)
