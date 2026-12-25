# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Optional, Tuple

import os
import requests

OPENCAGE_API_KEY = os.getenv("OPENCAGE_API_KEY", "")
OPENCAGE_URL = "https://api.opencagedata.com/geocode/v1/json"

def geocode_address(full_address: str) -> Optional[Tuple[float, float, None]]:
    """
    Zamienia polski adres na współrzędne WGS84.

    Zwraca:
        (latitude, longitude, None)

    OpenCage nie zwraca google'owego place_id, dlatego trzeci element
    pozostaje None dla zgodności ze starszym kodem projektu.
    """
    query = (full_address or "").strip()

    if len(query) < 3:
        return None

    params = {
        "q": query,
        "key": OPENCAGE_API_KEY,
        "countrycode": "pl",
        "language": "pl",
        "limit": 1,
        "address_only": 1,
        "no_annotations": 1,
        "no_record": 1,
    }

    try:
        response = requests.get(
            OPENCAGE_URL,
            params=params,
            timeout=15,
        )
        response.raise_for_status()

        payload = response.json()
        results = payload.get("results") or []

        if not results:
            return None

        geometry = results[0].get("geometry") or {}
        latitude = geometry.get("lat")
        longitude = geometry.get("lng")

        if latitude is None or longitude is None:
            return None

        latitude = float(latitude)
        longitude = float(longitude)

        if not (-90 <= latitude <= 90):
            return None

        if not (-180 <= longitude <= 180):
            return None

        return latitude, longitude, None

    except requests.RequestException as error:
        print(f"[GEOCODING] Błąd HTTP dla adresu {query!r}: {error}")
    except (TypeError, ValueError, KeyError) as error:
        print(f"[GEOCODING] Niepoprawna odpowiedź dla adresu {query!r}: {error}")
    except Exception as error:
        print(f"[GEOCODING] Nieoczekiwany błąd dla adresu {query!r}: {error}")

    return None
