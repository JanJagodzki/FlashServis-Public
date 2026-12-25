# -*- coding: utf-8 -*-
from __future__ import annotations

from myapp.utils.geocoding import geocode_address

def build_client_address(client) -> str:
    """
    Buduje możliwie dokładny adres do geokodowania.
    Puste elementy są pomijane.
    """
    parts = [
        getattr(client, "address", None),
        getattr(client, "postal_code", None),
        getattr(client, "city", None),
        getattr(client, "county", None),
        getattr(client, "voivodeship", None),
        "Polska",
    ]

    return ", ".join(str(part).strip() for part in parts if str(part or "").strip())

def ensure_coordinates(client, force: bool = False) -> bool:
    """
    Uzupełnia client.coordinates w formacie "lat,lon".

    Parametry:
        force=False:
            nie wykonuje zapytania, jeśli klient ma już współrzędne.

        force=True:
            przelicza współrzędne ponownie, np. po zmianie adresu.

    Zwraca:
        True  - współrzędne istnieją lub zostały poprawnie zapisane,
        False - adres był niepełny albo geokodowanie się nie udało.
    """
    existing = str(getattr(client, "coordinates", None) or "").strip()

    if existing and not force:
        return True

    full_address = build_client_address(client)

    # Samo "Polska" lub miejscowość bez żadnych danych to zbyt mało.
    meaningful_parts = [
        getattr(client, "address", None),
        getattr(client, "postal_code", None),
        getattr(client, "city", None),
    ]

    if not any(str(part or "").strip() for part in meaningful_parts):
        return False

    result = geocode_address(full_address)

    if not result:
        return False

    latitude, longitude, place_id = result

    client.coordinates = f"{latitude:.7f},{longitude:.7f}"
    client.place_id = place_id

    return True
