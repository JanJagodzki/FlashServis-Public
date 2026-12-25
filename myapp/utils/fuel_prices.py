"""Cached public Pb95 price cap; never substitute a fabricated pump price."""

import math
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo
from threading import Lock
import requests

URL = "https://public-api.finwire.pl/v1/fuel-prices"
SOURCE = "https://public-api.finwire.pl/datasets/fuel-max-prices"
_cache = None
_expiry = 0
_lock = Lock()

def parse_quote(payload, day):
    data = payload["data"]
    row = data["current"]
    price = float(row["pb95"])
    valid = date.fromisoformat(row["validFrom"])
    published = date.fromisoformat(data["asOf"])
    until = date.fromisoformat(row["validTo"]) if row.get("validTo") else None
    if (
        not math.isfinite(price)
        or not 0 < price < 100
        or valid > day
        or published > day
        or (day - published).days > 14
        or (until and until < day)
    ):
        raise ValueError("Brak aktualnej ceny Pb95.")
    return dict(
        price=price,
        date=valid.isoformat(),
        source="finwire.pl / Minister Energii",
        url=SOURCE,
        kind="Cena maksymalna Pb95",
        currency="PLN",
        unit="l",
    )

def petrol_quote():
    global _cache, _expiry
    with _lock:
        if time.monotonic() < _expiry:
            return _cache
        try:
            response = requests.get(URL, timeout=(3, 8))
            response.raise_for_status()
            quote = parse_quote(
                response.json(), datetime.now(ZoneInfo("Europe/Warsaw")).date()
            )
        except requests.RequestException, ValueError, KeyError, TypeError:
            _cache = None
            _expiry = time.monotonic() + 60
            return None
        _cache = quote
        _expiry = time.monotonic() + 3600
        return quote
