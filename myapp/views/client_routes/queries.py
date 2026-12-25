import re
from datetime import datetime
from myapp.models import Client, ServiceJob
from sqlalchemy import String, and_, cast, func, or_

PL_FROM = "ĄĘÓŁŚŻŹĆŃąęółśżźćń"

PL_TO = "AEOLSZZCNaeolszzcn"

def _root_voiv(s: str) -> str:
    s = (s or "").replace("\xa0", " ")
    s = re.sub(r"[\u200b\u200c\u200d\u00ad]", "", s)  # ZWSP/ZWNJ/ZWJ/soft hyphen
    s = re.sub(r"\s+", " ", s).strip()

    s = s.translate(str.maketrans(PL_FROM, PL_TO)).lower()
    return re.sub(r"(skie|ska)\b", "", s)

def _needle_ascii_lower_no_prefix(s: str) -> str:
    s = (s or "").replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(
        r"^\s*(woj(?:ew[oó]dztwo|\.)?[:\-]?\s+|pow(?:iat|\.)[:\-]?\s+|m\.\s+|miasto[:\-]?\s+|gm\.?\s+|gmina[:\-]?\s+)",
        "",
        s,
        flags=re.I,
    )

    s = s.translate(str.maketrans(PL_FROM, PL_TO))
    return s.lower()

def _strip_prefixes(s: str) -> str:
    s = (s or "").strip()
    return re.sub(r"^(m\.|miasto|gm\.|gmina|pow\.|powiat)\s+", "", s, flags=re.I)

def _col_ascii_lower(col):
    # to już masz, zostaw
    FROM = "ĄĘÓŁŚŻŹĆŃąęółśżźćń"
    TO = "AEOLSZZCNaeolszzcn"
    return func.lower(func.translate(col, FROM, TO))

def _needle_ascii_lower(s: str) -> str:

    s = _strip_prefixes(s or "")
    s = s.translate(str.maketrans(PL_FROM, PL_TO))
    return s.lower().strip()

def _col_ascii_lower_no_prefix(col):
    collapsed = func.regexp_replace(col, r"\s+", " ", "g")
    trimmed = func.trim(collapsed)
    no_pref = func.regexp_replace(
        trimmed,
        r"^\s*(woj(?:ew[oó]dztwo|\.)?[:\-]?\s+|pow(?:iat|\.)[:\-]?\s+|m\.\s+|miasto[:\-]?\s+|gm\.?\s+|gmina[:\-]?\s+)",
        "",
        "i",
    )
    FROM = "ĄĘÓŁŚŻŹĆŃąęółśżźćń"
    TO = "AEOLSZZCNaeolszzcn"
    return func.lower(func.translate(no_pref, FROM, TO))

def _visible_service_jobs_query():
    """
    Serwisy tylko rodzin klientów aktywnych.

    Jeżeli klient główny, klon albo podklient w tej samej rodzinie ma status
    Nieaktywny, wszystkie ServiceJob tej rodziny są wykluczane.
    """
    return ServiceJob.query.join(Client, ServiceJob.client_id == Client.id).filter(
        Client.service_jobs_visible_clause()
    )

def _visible_service_job_or_404(job_id: int):
    return _visible_service_jobs_query().filter(ServiceJob.id == job_id).first_or_404()

def _is_client_service_visible(client: Client) -> bool:
    return int(client.id) not in Client.hidden_service_client_ids()

def filtered_service_jobs(name="", date_from_text="", date_to_text="", voiv="", county=""):
    q = _visible_service_jobs_query()

    if name:
        # All client fields, accent-insensitive; each word may match a different field.
        search_text = _col_ascii_lower(
            func.concat_ws(
                " ",
                *[cast(column, String) for column in Client.__table__.columns],
                func.to_char(Client.last_service, "DD.MM.YYYY"),
            )
        )
        normalized = name.translate(str.maketrans(PL_FROM, PL_TO)).lower()
        word_match = and_(
            *[search_text.contains(word, autoescape=True) for word in normalized.split()]
        )
        matches = [word_match]
        # Only a phone-shaped query gets the digits-only alternative; a street
        # number in a mixed query must not match unrelated telephone numbers.
        digits = re.sub(r"\D", "", name)
        if len(digits) >= 3 and re.fullmatch(r"[+()\d\s.\-/]+", name):
            variants = [digits]
            if digits.startswith("48") and len(digits) == 11:
                variants.append(digits[2:])
            for phone in [Client.phone, Client.phone2, Client.phone3]:
                compact = func.regexp_replace(func.coalesce(phone, ""), "[^0-9]", "", "g")
                matches.extend(compact.contains(value, autoescape=True) for value in variants)
        q = q.filter(or_(*matches))

    if date_from_text:
        date_from = datetime.strptime(date_from_text, "%Y-%m-%d").date()
    else:
        date_from = None
    if date_to_text:
        date_to = datetime.strptime(date_to_text, "%Y-%m-%d").date()
    else:
        date_to = None
    if date_from:
        q = q.filter(ServiceJob.scheduled_date >= date_from)
    if date_to:
        q = q.filter(ServiceJob.scheduled_date <= date_to)

    if voiv:
        q = q.filter(
            _col_ascii_lower_no_prefix(Client.voivodeship)
            == _needle_ascii_lower_no_prefix(voiv)
        )
    if county:
        q = q.filter(
            _col_ascii_lower_no_prefix(Client.county) == _needle_ascii_lower_no_prefix(county)
        )

    return q
