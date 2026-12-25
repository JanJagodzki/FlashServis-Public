from __future__ import annotations

from collections import defaultdict
from datetime import date
from flask import g, url_for
from myapp.models import Client, Equipment, ServiceJob, ServiceSet, db, set_clients
from myapp.views.dashboard.coordinates import _resolve_coordinates, _root_client
from myapp.views.dashboard.filters import _normalise
from sqlalchemy import or_
from typing import Any
from werkzeug.routing import BuildError

def _safe_url_for(endpoint: str, **values: Any) -> str | None:
    try:
        return url_for(endpoint, **values)
    except BuildError:
        return None

def _hidden_service_client_ids() -> set[int]:
    """Request-local cache rodzin klientów wyłączonych z serwisów."""
    cached = getattr(g, "_hidden_service_client_ids", None)
    if cached is None:
        cached = Client.hidden_service_client_ids()
        g._hidden_service_client_ids = cached
    return cached

def _service_client_visible(client: Client) -> bool:
    """Ukrywa całą rodzinę klienta, jeżeli którykolwiek jej rekord jest nieaktywny."""
    return int(client.id) not in _hidden_service_client_ids()

def _address(primary: Client, fallback: Client | None = None) -> str:
    fallback = fallback or primary
    parts = (
        primary.address or fallback.address,
        primary.postal_code or fallback.postal_code,
        primary.city or fallback.city,
    )
    return ", ".join(str(part).strip() for part in parts if str(part or "").strip())

def _client_base(client: Client) -> dict[str, Any]:
    root = _root_client(client)
    coords, coordinate_source, raw_coordinate = _resolve_coordinates(client)
    return {
        "id": int(root.id),
        "client_id": int(root.id),
        "source_client_ids": [int(client.id)],
        "name": root.name or client.name or "Klient bez nazwy",
        "phone": root.phone or client.phone or "",
        "address": _address(root, client),
        "city": root.city or client.city or "",
        "county": root.county or client.county or "",
        "voivodeship": root.voivodeship or client.voivodeship or "",
        "latitude": coords[0] if coords else None,
        "longitude": coords[1] if coords else None,
        "has_coordinates": coords is not None,
        "coordinate_source": coordinate_source,
        "coordinate_raw_present": bool(raw_coordinate),
        "client_url": _safe_url_for("client.edit_client", client_id=root.id),
        "services": [],
        "job_ids": [],
        "assignable_job_ids": [],
        "set_ids": [],
        "route_order": None,
    }

def _merge_client_source(item: dict[str, Any], client: Client) -> None:
    source_id = int(client.id)
    if source_id not in item["source_client_ids"]:
        item["source_client_ids"].append(source_id)

    if not item["has_coordinates"]:
        coords, source, raw = _resolve_coordinates(client)
        if coords:
            item["latitude"], item["longitude"] = coords
            item["has_coordinates"] = True
            item["coordinate_source"] = source
            item["coordinate_raw_present"] = bool(raw)

def _job_payload(job: ServiceJob, equipment: Equipment | None = None) -> dict[str, Any]:
    return {
        "id": int(job.id),
        "date": job.scheduled_date.isoformat() if job.scheduled_date else None,
        "time": job.start_time.strftime("%H:%M") if job.start_time else None,
        "completed": bool(job.completed),
        "equipment": equipment.name if equipment else "",
        "set_id": int(job.set_id) if job.set_id else None,
        "kp_order": int(job.kp_order) if job.kp_order is not None else None,
    }

def _finish_client(item: dict[str, Any]) -> dict[str, Any]:
    dates = [service["date"] for service in item["services"] if service.get("date")]
    item["service_count"] = len(item["services"])
    item["date_from"] = min(dates) if dates else None
    item["date_to"] = max(dates) if dates else None

    # Marker bierze najwcześniejszy niezakończony termin klienta.
    item["service_date"] = item["date_from"]

    item["source_client_ids"] = sorted(set(item["source_client_ids"]))
    item["set_ids"] = sorted({int(value) for value in item["set_ids"] if value})
    item["job_ids"] = sorted({int(value) for value in item["job_ids"] if value})
    item["assignable_job_ids"] = sorted(
        {int(value) for value in item["assignable_job_ids"] if value}
    )
    return item

def _active_set_memberships(client_ids: set[int]) -> dict[int, set[int]]:
    result: dict[int, set[int]] = defaultdict(set)
    if not client_ids:
        return result

    relation_rows = (
        db.session.query(set_clients.c.client_id, set_clients.c.set_id)
        .join(ServiceSet, ServiceSet.id == set_clients.c.set_id)
        .filter(
            set_clients.c.client_id.in_(client_ids),
            ServiceSet.is_complete.is_(False),
        )
        .all()
    )
    for client_id, set_id in relation_rows:
        result[int(client_id)].add(int(set_id))

    job_rows = (
        db.session.query(ServiceJob.client_id, ServiceJob.set_id)
        .join(ServiceSet, ServiceSet.id == ServiceJob.set_id)
        .filter(
            ServiceJob.client_id.in_(client_ids),
            ServiceJob.set_id.isnot(None),
            ServiceSet.is_complete.is_(False),
        )
        .distinct()
        .all()
    )
    for client_id, set_id in job_rows:
        result[int(client_id)].add(int(set_id))
    return result

def _matching_clients(
    date_from: date | None,
    date_to: date | None,
    status: str,
    voivodeship: str = "",
    county: str = "",
) -> tuple[list[dict[str, Any]], int]:
    query = (
        db.session.query(ServiceJob, Client, Equipment)
        .join(Client, Client.id == ServiceJob.client_id)
        .outerjoin(Equipment, Equipment.id == ServiceJob.equipment_id)
    )

    # Puste daty = brak ograniczenia. Domyślnie widoczne są wszystkie otwarte serwisy.
    if date_from is not None:
        query = query.filter(ServiceJob.scheduled_date >= date_from)
    if date_to is not None:
        query = query.filter(ServiceJob.scheduled_date <= date_to)

    if status == "open":
        query = query.filter(
            or_(ServiceJob.completed.is_(False), ServiceJob.completed.is_(None))
        )
    elif status == "completed":
        query = query.filter(ServiceJob.completed.is_(True))

    rows = query.order_by(
        ServiceJob.scheduled_date.asc().nullslast(),
        ServiceJob.start_time.asc().nullslast(),
        ServiceJob.id.asc(),
    ).all()

    grouped: dict[int, dict[str, Any]] = {}
    for job, client, equipment in rows:
        if not _service_client_visible(client):
            continue
        root = _root_client(client)
        key = int(root.id)
        if key not in grouped:
            grouped[key] = _client_base(client)
        else:
            _merge_client_source(grouped[key], client)

        item = grouped[key]
        item["services"].append(_job_payload(job, equipment))
        item["job_ids"].append(int(job.id))
        if not job.completed and job.set_id is None:
            item["assignable_job_ids"].append(int(job.id))

    all_source_ids = {
        source_id for item in grouped.values() for source_id in item["source_client_ids"]
    } | set(grouped.keys())
    memberships = _active_set_memberships(all_source_ids)

    selected_voiv = _normalise(voivodeship)
    selected_county = _normalise(county)
    output: list[dict[str, Any]] = []
    missing = 0

    for canonical_id, item in grouped.items():
        set_ids: set[int] = set()
        for source_id in item["source_client_ids"] + [canonical_id]:
            set_ids.update(memberships.get(source_id, set()))
        item["set_ids"] = sorted(set_ids)
        item["is_free"] = not set_ids
        _finish_client(item)

        if selected_voiv and _normalise(item["voivodeship"]) != selected_voiv:
            continue
        if selected_county and _normalise(item["county"]) != selected_county:
            continue

        if not item["has_coordinates"]:
            missing += 1
        output.append(item)

    output.sort(
        key=lambda item: (
            item["date_from"] or "9999-12-31",
            str(item["name"]).casefold(),
        )
    )
    return output, missing
