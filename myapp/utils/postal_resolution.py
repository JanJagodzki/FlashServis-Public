"""Resolve complete postal addresses without choosing an arbitrary county."""

import re
import unicodedata
from functools import lru_cache
from .postal_loader import df_postal

FIELDS = ("Kod", "Miejscowość", "Gmina", "Powiat", "Województwo")

def normalize_name(value):
    value = str(value or "").strip().lower().replace("ł", "l")
    value = "".join(
        c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", value)

def normalize_postcode(value):
    value = str(value or "").strip()
    if not re.fullmatch(r"[0-9\s-]+", value):
        return ""
    digits = re.sub(r"\D", "", value)
    if len(digits) == 5:
        return digits[:2] + "-" + digits[2:]
    return ""

@lru_cache(maxsize=1)
def _index():
    result = {}
    for values in df_postal[list(FIELDS)].drop_duplicates().itertuples(index=False, name=None):
        row = dict(zip(FIELDS, values))
        code = normalize_postcode(row["Kod"])
        if code:
            row["Kod"] = code
            result.setdefault(code, []).append(row)
    for rows in result.values():
        rows.sort(key=lambda r: tuple(r[k] for k in FIELDS[1:]))
    return result

def postal_candidates(code, city=""):
    rows = _index().get(normalize_postcode(code), [])
    if city:
        rows = [r for r in rows if normalize_name(r["Miejscowość"]) == normalize_name(city)]
    return rows

def resolve_location(code, city="", county="", voivodeship=""):
    rows = postal_candidates(code, city)
    pairs = {(r["Powiat"], r["Województwo"]) for r in rows}
    if len(pairs) > 1:
        rows = [
            r
            for r in rows
            if (not county or normalize_name(r["Powiat"]) == normalize_name(county))
            and (
                not voivodeship
                or normalize_name(r["Województwo"]) == normalize_name(voivodeship)
            )
        ]
        pairs = {(r["Powiat"], r["Województwo"]) for r in rows}
    if len(pairs) != 1:
        return None
    return rows[0]

def address_from_form(form):
    raw = form.get("postal_code", "").strip()
    code = normalize_postcode(raw)
    city = form.get("city", "").strip()
    county = form.get("county", "").strip()
    voiv = form.get("voivodeship", "").strip()
    if raw and not code:
        raise ValueError("Podaj kod pocztowy w formacie 00-000.")
    rows = postal_candidates(code)
    if rows:
        if not city or not postal_candidates(code, city):
            raise ValueError("Wybierz miejscowość pasującą do pełnego kodu pocztowego.")
        chosen = resolve_location(code, city, county, voiv)
        if not chosen:
            raise ValueError("Wybierz właściwy powiat i województwo dla tej miejscowości.")
        county, voiv = chosen["Powiat"], chosen["Województwo"]
    return {
        "postal_code": code or None,
        "city": city or None,
        "county": county or None,
        "voivodeship": voiv or None,
    }
