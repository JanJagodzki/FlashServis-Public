from __future__ import annotations

from myapp.models import Client, Equipment, ServiceJob, ServiceSet, db
from myapp.views.dashboard.clients import (
    _client_base,
    _finish_client,
    _job_payload,
    _merge_client_source,
    _safe_url_for,
    _service_client_visible,
)
from myapp.views.dashboard.coordinates import (
    _parse_coordinates,
    _resolve_coordinates,
    _root_client,
)
from typing import Any

def _set_source_client_ids(service_set: ServiceSet) -> set[int]:
    relation_ids = {int(client.id) for client in service_set.clients}
    job_ids = {
        int(client_id)
        for (client_id,) in (
            db.session.query(ServiceJob.client_id)
            .filter(ServiceJob.set_id == service_set.id)
            .distinct()
            .all()
        )
        if client_id
    }
    return relation_ids | job_ids

def _canonical_set_clients(service_set: ServiceSet) -> list[Client]:
    ids = _set_source_client_ids(service_set)
    if not ids:
        return []
    clients = Client.query.filter(Client.id.in_(ids)).all()
    canonical: dict[int, Client] = {}
    for client in clients:
        if not _service_client_visible(client):
            continue
        root = _root_client(client)
        canonical.setdefault(int(root.id), root)
    return list(canonical.values())

def _sets_payload() -> list[dict[str, Any]]:
    sets = (
        ServiceSet.query.filter(ServiceSet.is_complete.is_(False))
        .order_by(ServiceSet.execution_date.asc().nullslast(), ServiceSet.id.desc())
        .all()
    )
    output: list[dict[str, Any]] = []
    for service_set in sets:
        clients = _canonical_set_clients(service_set)
        output.append(
            {
                "id": int(service_set.id),
                "name": service_set.name,
                "execution_date": (
                    service_set.execution_date.isoformat()
                    if service_set.execution_date
                    else None
                ),
                "clients": len(clients),
                "with_coordinates": sum(
                    1 for client in clients if _resolve_coordinates(client)[0]
                ),
                "details_url": _safe_url_for("zestawy.zestaw_wpisy", set_id=service_set.id),
            }
        )
    return output

def _route_clients(service_set: ServiceSet) -> list[dict[str, Any]]:
    grouped: dict[int, dict[str, Any]] = {}
    first_seen = 0

    rows = (
        db.session.query(ServiceJob, Client, Equipment)
        .join(Client, Client.id == ServiceJob.client_id)
        .outerjoin(Equipment, Equipment.id == ServiceJob.equipment_id)
        .filter(ServiceJob.set_id == service_set.id)
        .order_by(
            ServiceJob.kp_order.asc().nullslast(),
            ServiceJob.scheduled_date.asc().nullslast(),
            ServiceJob.start_time.asc().nullslast(),
            ServiceJob.id.asc(),
        )
        .all()
    )

    for job, client, equipment in rows:
        if not _service_client_visible(client):
            continue
        root = _root_client(client)
        key = int(root.id)
        if key not in grouped:
            first_seen += 1
            grouped[key] = _client_base(client)
            grouped[key]["fallback_order"] = first_seen
        else:
            _merge_client_source(grouped[key], client)

        item = grouped[key]
        item["services"].append(_job_payload(job, equipment))
        item["job_ids"].append(int(job.id))
        item["set_ids"].append(int(service_set.id))
        if job.kp_order is not None:
            order = int(job.kp_order)
            item["route_order"] = (
                order if item["route_order"] is None else min(item["route_order"], order)
            )

    for client in service_set.clients:
        if not _service_client_visible(client):
            continue
        root = _root_client(client)
        key = int(root.id)
        if key not in grouped:
            first_seen += 1
            grouped[key] = _client_base(client)
            grouped[key]["fallback_order"] = first_seen
        else:
            _merge_client_source(grouped[key], client)
        grouped[key]["set_ids"].append(int(service_set.id))

    output: list[dict[str, Any]] = []
    for item in grouped.values():
        _finish_client(item)
        output.append(item)

    output.sort(
        key=lambda item: (
            item["route_order"] is None,
            item["route_order"] if item["route_order"] is not None else 999999,
            item.get("fallback_order", 999999),
            str(item["name"]).casefold(),
        )
    )
    for position, item in enumerate(output, start=1):
        item["position"] = position
    return output

def _set_start_point(service_set: ServiceSet) -> dict[str, Any] | None:
    coords = _parse_coordinates(service_set.starting_point_coords)
    if not coords:
        return None
    return {
        "latitude": coords[0],
        "longitude": coords[1],
        "label": service_set.starting_point_text or "Punkt startowy",
    }

def _selected_set_payload(
    service_set: ServiceSet, route_clients: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "id": int(service_set.id),
        "name": service_set.name,
        "execution_date": (
            service_set.execution_date.isoformat() if service_set.execution_date else None
        ),
        "details_url": _safe_url_for("zestawy.zestaw_wpisy", set_id=service_set.id),
        "print_kp_url": _safe_url_for("zestawy.druk_kp_2up_landscape", set_id=service_set.id),
        "start_point": _set_start_point(service_set),
        "clients_total": len(route_clients),
        "clients_on_map": sum(1 for item in route_clients if item["has_coordinates"]),
        "clients_without_coordinates": sum(
            1 for item in route_clients if not item["has_coordinates"]
        ),
    }
