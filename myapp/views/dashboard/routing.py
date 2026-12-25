from __future__ import annotations

import requests
from flask import jsonify, request
from flask_login import login_required
from myapp.views.dashboard.blueprint import dashboard_bp
from myapp.views.dashboard.coordinates import _valid_pair
from myapp.views.dashboard.filters import _normalise
from typing import Any

OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1/driving/{coordinates}"

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"

OSRM_CHUNK_SIZE = 20

HTTP_HEADERS = {"User-Agent": "FlashServis-route-planner/3.0"}

_BORDER_CACHE: dict[str, dict[str, Any]] = {}

def _nominatim_feature(query: str) -> dict[str, Any] | None:
    response = requests.get(
        NOMINATIM_SEARCH_URL,
        params={
            "q": query,
            "format": "jsonv2",
            "limit": 1,
            "countrycodes": "pl",
            "polygon_geojson": 1,
            "addressdetails": 1,
        },
        headers=HTTP_HEADERS,
        timeout=20,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        return None
    result = results[0]
    geometry = result.get("geojson")
    if not geometry:
        return None
    return {
        "type": "Feature",
        "properties": {
            "name": result.get("display_name") or query,
            "osm_id": result.get("osm_id"),
        },
        "geometry": geometry,
    }

@dashboard_bp.route("/api/planner/borders")
@login_required
def api_planner_borders():
    voivodeship = str(request.args.get("voivodeship") or "").strip()
    if not voivodeship:
        return jsonify(
            {
                "voivodeship": {"type": "FeatureCollection", "features": []},
                "counties": {"type": "FeatureCollection", "features": []},
            }
        )

    cache_key = _normalise(voivodeship)
    if cache_key in _BORDER_CACHE:
        return jsonify(_BORDER_CACHE[cache_key])

    payload: dict[str, Any] = {
        "voivodeship": {"type": "FeatureCollection", "features": []},
        "counties": {"type": "FeatureCollection", "features": []},
    }
    try:
        feature = _nominatim_feature(f"województwo {voivodeship}, Polska")
        if feature:
            feature["properties"]["name"] = voivodeship
            payload["voivodeship"]["features"].append(feature)
        else:
            payload["warning"] = "Nie znaleziono granicy wybranego województwa."
    except Exception:
        payload["warning"] = "Nie udało się pobrać granic administracyjnych."

    _BORDER_CACHE[cache_key] = payload
    return jsonify(payload)

@dashboard_bp.route("/api/planner/road-route", methods=["POST"])
@login_required
def api_planner_road_route():
    data = request.get_json(silent=True) or {}
    raw_points = data.get("points") or []

    points: list[tuple[float, float]] = []
    for raw in raw_points:
        try:
            lat = float(raw.get("latitude"))
            lon = float(raw.get("longitude"))
        except AttributeError, TypeError, ValueError:
            continue
        if _valid_pair(lat, lon):
            point = (lat, lon)
            if not points or point != points[-1]:
                points.append(point)

    if len(points) < 2:
        return (
            jsonify({"error": "Do wyznaczenia trasy potrzebne są co najmniej dwa punkty."}),
            400,
        )
    if len(points) > 120:
        return (
            jsonify(
                {"error": "Zestaw ma więcej niż 120 punktów. Pokazuję linię uproszczoną."}
            ),
            400,
        )

    geometry: list[list[float]] = []
    total_distance = 0.0
    total_duration = 0.0

    try:
        start_index = 0
        while start_index < len(points) - 1:
            end_index = min(start_index + OSRM_CHUNK_SIZE - 1, len(points) - 1)
            chunk = points[start_index : end_index + 1]
            coordinates = ";".join(f"{lon:.7f},{lat:.7f}" for lat, lon in chunk)
            response = requests.get(
                OSRM_ROUTE_URL.format(coordinates=coordinates),
                params={
                    "overview": "simplified",
                    "geometries": "geojson",
                    "steps": "false",
                },
                timeout=25,
                headers=HTTP_HEADERS,
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("code") != "Ok" or not payload.get("routes"):
                raise RuntimeError(
                    payload.get("message") or payload.get("code") or "Brak trasy"
                )

            route = payload["routes"][0]
            segment = [
                [float(lat), float(lon)]
                for lon, lat in route.get("geometry", {}).get("coordinates", [])
            ]
            if geometry and segment and geometry[-1] == segment[0]:
                segment = segment[1:]
            geometry.extend(segment)
            total_distance += float(route.get("distance") or 0)
            total_duration += float(route.get("duration") or 0)

            if end_index >= len(points) - 1:
                break
            start_index = end_index
    except Exception as exc:
        return (
            jsonify(
                {
                    "error": "Nie udało się dopasować trasy do dróg.",
                    "details": str(exc),
                }
            ),
            502,
        )

    if len(geometry) < 2:
        return jsonify({"error": "Silnik trasowania nie zwrócił geometrii."}), 502

    return jsonify(
        {
            "success": True,
            "geometry": geometry,
            "distance_km": round(total_distance / 1000.0, 2),
            "duration_minutes": int(round(total_duration / 60.0)),
        }
    )

@dashboard_bp.route("/api/planner/geocode-start", methods=["POST"])
@login_required
def api_planner_geocode_start():
    data = request.get_json(silent=True) or {}
    query = str(data.get("query") or "").strip()
    if not query:
        return jsonify({"success": False, "error": "Podaj miejsce startowe."}), 400

    try:
        response = requests.get(
            NOMINATIM_SEARCH_URL,
            params={
                "q": f"{query}, Polska",
                "format": "jsonv2",
                "limit": 1,
                "countrycodes": "pl",
                "addressdetails": 1,
            },
            headers=HTTP_HEADERS,
            timeout=20,
        )
        response.raise_for_status()
        results = response.json()
        if not results:
            return (
                jsonify(
                    {"success": False, "error": "Nie znaleziono podanego miejsca startowego."}
                ),
                404,
            )

        result = results[0]
        lat = float(result["lat"])
        lon = float(result["lon"])
        if not _valid_pair(lat, lon):
            raise ValueError("Nieprawidłowe współrzędne")

        return jsonify(
            {
                "success": True,
                "start_point": {
                    "latitude": round(lat, 7),
                    "longitude": round(lon, 7),
                    "label": result.get("display_name") or query,
                },
            }
        )
    except requests.RequestException:
        return (
            jsonify({"success": False, "error": "Usługa wyszukiwania adresu nie odpowiada."}),
            502,
        )
    except KeyError, TypeError, ValueError:
        return jsonify({"success": False, "error": "Nie udało się odczytać lokalizacji."}), 502
