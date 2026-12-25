import math
from copy import deepcopy

licznik = 0

def haversine(coord1, coord2):
    R = 6371  # promień Ziemi w km
    lat1, lon1 = coord1
    lat2, lon2 = coord2
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def nearest_neighbor_route(clients, start_coords):
    """
    Zwraca listę klientów w kolejności optymalnej wg algorytmu Nearest Neighbor.
    Zakłada, że każdy klient ma .coordinates jako string "lat,lon".
    """
    unvisited = deepcopy(clients)
    route = []
    current_point = start_coords

    while unvisited:
        nearest = min(
            unvisited,
            key=lambda c: haversine(
                current_point, tuple(map(float, c.coordinates.split(",")))
            ),
        )
        route.append(nearest)
        current_point = tuple(map(float, nearest.coordinates.split(",")))
        unvisited.remove(nearest)

    return route
