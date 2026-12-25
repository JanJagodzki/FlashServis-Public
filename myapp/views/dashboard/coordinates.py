from __future__ import annotations

import ast
import json
import re
from myapp.models import Client, GeoEntry
from sqlalchemy import func
from typing import Any, Iterable

POLAND_LAT_RANGE = (48.0, 56.5)

POLAND_LON_RANGE = (13.0, 25.5)

def _to_float(value: Any) -> float | None:
    try:
        if isinstance(value, str):
            value = value.strip().replace(" ", "")
            if "," in value and "." not in value:
                value = value.replace(",", ".")
        return float(value)
    except TypeError, ValueError:
        return None

def _valid_pair(lat: float, lon: float) -> bool:
    return -90 <= lat <= 90 and -180 <= lon <= 180

def _poland_pair(lat: float, lon: float) -> bool:
    return (
        POLAND_LAT_RANGE[0] <= lat <= POLAND_LAT_RANGE[1]
        and POLAND_LON_RANGE[0] <= lon <= POLAND_LON_RANGE[1]
    )

def _choose_coordinate_pair(numbers: Iterable[Any]) -> tuple[float, float] | None:
    values = [_to_float(value) for value in numbers]
    values = [value for value in values if value is not None and abs(value) <= 180]
    if len(values) < 2:
        return None

    pairs: list[tuple[float, float]] = []
    for index, first in enumerate(values):
        for second in values[index + 1 :]:
            pairs.append((first, second))
            pairs.append((second, first))

    for lat, lon in pairs:
        if _poland_pair(lat, lon):
            return round(lat, 7), round(lon, 7)

    for lat, lon in pairs:
        if _valid_pair(lat, lon):
            return round(lat, 7), round(lon, 7)
    return None

def _parse_coordinates(value: Any) -> tuple[float, float] | None:
    """Czyta m.in. lat,lon, lon,lat, JSON, dict/list, WKT/EWKT i URL Google."""
    if value is None:
        return None

    if isinstance(value, dict):
        lat = value.get("lat", value.get("latitude", value.get("y")))
        lon = value.get(
            "lng",
            value.get("lon", value.get("longitude", value.get("x"))),
        )
        pair = _choose_coordinate_pair([lat, lon])
        if pair:
            return pair
        coords = value.get("coordinates")
        if isinstance(coords, (list, tuple)):
            return _choose_coordinate_pair(coords[:2])

    if isinstance(value, (list, tuple)):
        return _choose_coordinate_pair(value[:2])

    text = str(value).strip()
    if not text:
        return None

    for loader in (json.loads, ast.literal_eval):
        try:
            parsed = loader(text)
        except Exception:
            continue
        if parsed != value:
            pair = _parse_coordinates(parsed)
            if pair:
                return pair

    lat_match = re.search(
        r"(?:lat|latitude|szeroko(?:ść|sc))\s*[:=]\s*([-+]?\d{1,3}(?:[\.,]\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    lon_match = re.search(
        r"(?:lng|lon|longitude|długo(?:ść|sc))\s*[:=]\s*([-+]?\d{1,3}(?:[\.,]\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if lat_match and lon_match:
        pair = _choose_coordinate_pair([lat_match.group(1), lon_match.group(1)])
        if pair:
            return pair

    point_match = re.search(
        r"POINT(?:\s+Z)?\s*\(\s*([-+]?\d{1,3}(?:[\.,]\d+)?)\s+"
        r"([-+]?\d{1,3}(?:[\.,]\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if point_match:
        lon = _to_float(point_match.group(1))
        lat = _to_float(point_match.group(2))
        if lat is not None and lon is not None and _valid_pair(lat, lon):
            return round(lat, 7), round(lon, 7)

    url_match = re.search(
        r"(?:/@|[?&](?:q|query)=)\s*([-+]?\d{1,3}(?:\.\d+)?)\s*[,;]"
        r"\s*([-+]?\d{1,3}(?:\.\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if url_match:
        pair = _choose_coordinate_pair(url_match.groups())
        if pair:
            return pair

    decimal_comma_match = re.search(
        r"([-+]?\d{1,2},\d+)\s*[;|/]\s*([-+]?\d{1,3},\d+)",
        text,
    )
    if decimal_comma_match:
        pair = _choose_coordinate_pair(decimal_comma_match.groups())
        if pair:
            return pair

    tokens = re.findall(r"[-+]?\d{1,4}(?:[\.,]\d+)?", text)
    pair = _choose_coordinate_pair(tokens)
    if pair:
        return pair

    parts = re.findall(r"[-+]?\d+", text)
    if len(parts) == 4 and "." not in text:
        pair = _choose_coordinate_pair([f"{parts[0]}.{parts[1]}", f"{parts[2]}.{parts[3]}"])
        if pair:
            return pair

    return None

def _root_client(client: Client) -> Client:
    """Zwraca klienta nadrzędnego i chroni przed pętlą w danych."""
    current = client
    visited: set[int] = set()
    while current.parent is not None and int(current.id) not in visited:
        visited.add(int(current.id))
        current = current.parent
    return current

def _related_clients(client: Client) -> list[Client]:
    root = _root_client(client)
    result = [root]
    seen = {int(root.id)}
    try:
        for clone in root.clones:
            if int(clone.id) not in seen:
                seen.add(int(clone.id))
                result.append(clone)
    except Exception:
        pass
    return result

def _geo_entry_coordinates(
    names: Iterable[str],
) -> tuple[tuple[float, float], str] | None:
    cleaned_names = [str(name or "").strip() for name in names if str(name or "").strip()]
    for name in cleaned_names:
        entry = (
            GeoEntry.query.filter(func.lower(func.trim(GeoEntry.name)) == name.lower())
            .order_by(GeoEntry.created_at.desc().nullslast(), GeoEntry.id.desc())
            .first()
        )
        if entry:
            lat = float(entry.latitude)
            lon = float(entry.longitude)
            if _valid_pair(lat, lon):
                return (round(lat, 7), round(lon, 7)), "GeoEntry"
    return None

def _resolve_coordinates(client: Client) -> tuple[tuple[float, float] | None, str, str]:
    """Szybkie rozwiązywanie współrzędnych bez zapytań N+1 o klony."""
    raw = str(client.coordinates or "").strip()
    coords = _parse_coordinates(client.coordinates)
    if coords:
        return coords, "klient", raw

    root = _root_client(client)
    if int(root.id) != int(client.id):
        root_raw = str(root.coordinates or "").strip()
        root_coords = _parse_coordinates(root.coordinates)
        if root_coords:
            return root_coords, "klient nadrzędny", root_raw

    # GeoEntry jest tańsze niż ładowanie listy wszystkich klonów klienta.
    geo_result = _geo_entry_coordinates([client.name or "", root.name or ""])
    if geo_result:
        geo_coords, source = geo_result
        return geo_coords, source, ""

    # Klony sprawdzamy dopiero jako ostatnią deskę ratunku.
    try:
        for clone in root.clones:
            if int(clone.id) in {int(client.id), int(root.id)}:
                continue
            clone_raw = str(clone.coordinates or "").strip()
            clone_coords = _parse_coordinates(clone.coordinates)
            if clone_coords:
                return clone_coords, "powiązany klient", clone_raw
    except Exception:
        pass

    return None, "brak", raw
