"""Odległości w linii prostej i czasy przejazdu z OSRM."""

import math
import requests

def distance(a, b):
    p, q = map(math.radians, (a[0], b[0]))
    x = (
        math.sin((q - p) / 2) ** 2
        + math.cos(p) * math.cos(q) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    )
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, max(0, x))))

class UnroutablePoint(ValueError):
    pass

def road_matrix(points):
    """Road distances in meters; never enable OSRM fallback_speed estimates."""
    coordinates = ";".join(f"{lon:.7f},{lat:.7f}" for lat, lon in points)
    url = "https://router.project-osrm.org/table/v1/driving/" + coordinates
    try:
        response = requests.get(
            url,
            params={
                "annotations": "distance,duration",
                "radiuses": ";".join(["100"] * len(points)),
                "generate_hints": "false",
            },
            timeout=(5, 45),
        )
        data = response.json()
        if data.get("code") == "NoSegment":
            raise UnroutablePoint(
                "Nie znaleziono drogi w odległości 100 m od lokalizacji. Sprawdź punkt startowy."
            )
        response.raise_for_status()
        if data.get("code") != "Ok" or data.get("fallback_speed_cells"):
            raise ValueError()
        n = len(points)
        for key in ["distances", "durations"]:
            matrix = data.get(key)
            if not isinstance(matrix, list) or len(matrix) != n:
                raise ValueError()
            for row in matrix:
                if not isinstance(row, list) or len(row) != n:
                    raise ValueError()
                if any(
                    v is not None
                    and (not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0)
                    for v in row
                ):
                    raise ValueError()
        for key in ["sources", "destinations"]:
            if len(data.get(key, [])) != n:
                raise ValueError()
            if any(
                point is None or point.get("distance", float("inf")) > 100
                for point in data[key]
            ):
                raise ValueError()
        return data["distances"], data["durations"]
    except UnroutablePoint:
        raise
    except requests.RequestException, ValueError, TypeError, KeyError:
        raise ValueError(
            "Nie udało się obliczyć tras drogowych. Spróbuj ponownie lub sprawdź lokalizacje klientów (maks. 100 m od drogi). Nie zastosowano odległości szacunkowych."
        ) from None
