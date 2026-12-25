"""Read-only client locations and upcoming service map."""

from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Blueprint, jsonify, request
from flask_login import login_required
from sqlalchemy.orm import joinedload
from myapp import db
from myapp.models import Client, ServiceJob, ServiceSet, GeoEntry
from myapp.views.dashboard.coordinates import _parse_coordinates, _resolve_coordinates

location_bp = Blueprint("locations", __name__)

def _client_payload(client, coords=None, source="brak"):
    return dict(
        id=client.id,
        name=client.name or "Klient bez nazwy",
        address=", ".join(p for p in [client.address, client.postal_code, client.city] if p),
        latitude=coords[0] if coords else None,
        longitude=coords[1] if coords else None,
        source=source,
        jobs=[],
    )

@location_bp.get("/api/locations/client/<int:client_id>")
@login_required
def client_location(client_id):
    client = db.session.get(Client, client_id)
    if client is None:
        return jsonify(error="Nie znaleziono klienta."), 404
    coords, source, _ = _resolve_coordinates(client)
    if coords is None and request.args.get("geocode") == "1":
        from myapp.utils.geocoding import geocode_address

        address = ", ".join(
            p
            for p in [
                client.address,
                client.postal_code,
                client.city,
                client.voivodeship,
                "Polska",
            ]
            if p
        )
        if not client.city and not client.address:
            return jsonify(error="Brak adresu klienta. Uzupełnij go w karcie klienta."), 422
        result = geocode_address(address)
        if result:
            coords, source = result[:2], "wyszukane po adresie, sprawdź dokładność"
    response = jsonify(_client_payload(client, coords, source))
    response.headers["Cache-Control"] = "private, no-store"
    return response

@location_bp.get("/api/locations/upcoming")
@login_required
def upcoming_locations():
    today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    query = ServiceJob.query.filter(
        ServiceJob.completed.is_(False), ServiceJob.scheduled_date >= today
    )
    near_client = request.args.get("near_client", type=int)
    center = None
    if "near_client" in request.args:
        if near_client:
            client = db.session.get(Client, near_client)
        else:
            client = None
        if client is None:
            return jsonify(error="Nie znaleziono klienta."), 404
        coords, source, _ = _resolve_coordinates(client)
        if coords is None:
            return jsonify(
                error="Brak zapisanej lokalizacji klienta. Uzupełnij współrzędne w jego karcie."
            ), 422
        center = _client_payload(client, coords, source)
    if center is None:
        raw_set = request.args.get("set_id")
    else:
        raw_set = None
    set_name = None
    if raw_set:
        try:
            service_set = db.session.get(ServiceSet, int(raw_set))
        except ValueError:
            service_set = None
        if service_set is None:
            return jsonify(error="Nie znaleziono zestawu."), 404
        query = query.filter(ServiceJob.set_id == service_set.id)
        set_name = service_set.name
    # Bulk loading avoids one lookup per pin and never starts bulk external geocoding.
    clients = {c.id: c for c in Client.query.all()}
    hidden = Client.hidden_service_client_ids()
    geo = {}
    for item in GeoEntry.query.order_by(GeoEntry.created_at, GeoEntry.id).all():
        coords = _parse_coordinates(f"{item.latitude},{item.longitude}")
        if coords:
            geo[(item.name or "").strip().casefold()] = coords
    groups = {}
    jobs = (
        query.options(joinedload(ServiceJob.equipment))
        .order_by(ServiceJob.scheduled_date, ServiceJob.id)
        .all()
    )
    for job in jobs:
        client = clients.get(job.client_id)
        if client is None or client.id in hidden:
            continue
        if client.id not in groups:
            coords = _parse_coordinates(client.coordinates)
            source = "klient"
            ancestor = client
            seen = {client.id}
            while (
                coords is None
                and ancestor.parent_id in clients
                and ancestor.parent_id not in seen
            ):
                ancestor = clients[ancestor.parent_id]
                seen.add(ancestor.id)
                coords = _parse_coordinates(ancestor.coordinates)
                source = "klient nadrzędny"
            if coords is None:
                coords = geo.get((client.name or "").strip().casefold()) or geo.get(
                    (ancestor.name or "").strip().casefold()
                )
                source = "zapisana lokalizacja"
            groups[client.id] = _client_payload(client, coords, source if coords else "brak")
        groups[client.id]["jobs"].append(
            dict(
                id=job.id,
                date=job.scheduled_date.isoformat(),
                equipment=job.equipment.name if job.equipment else "Serwis",
                url=f"/service_jobs/{job.id}/mobile",
            )
        )
    points = list(groups.values())
    missing_count = sum(p["latitude"] is None for p in points)
    if center is not None:
        from math import radians, sin, cos, atan2, sqrt

        def distance(point):
            lat1, lat2 = radians(center["latitude"]), radians(point["latitude"])
            dlat = lat2 - lat1
            dlon = radians(point["longitude"] - center["longitude"])
            a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
            return 6371.0088 * 2 * atan2(sqrt(min(1, a)), sqrt(max(0, 1 - a)))

        nearby = []
        for point in points:
            if point["id"] == center["id"] or point["latitude"] is None:
                continue
            km = distance(point)
            if km <= 30:
                point["distance_km"] = round(km, 1)
                nearby.append(point)
        points = sorted(nearby, key=lambda p: (p["distance_km"], p["name"], p["id"]))
    response = jsonify(
        today=today.isoformat(),
        set_name=set_name,
        clients=points,
        center=center,
        radius_km=30 if center else None,
        jobs_count=sum(len(p["jobs"]) for p in points),
        missing_count=missing_count,
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response
