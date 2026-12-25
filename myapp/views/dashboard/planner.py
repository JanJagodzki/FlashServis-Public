from __future__ import annotations

from flask import jsonify, render_template, request
from flask_login import login_required
from myapp.models import Client, ServiceSet, db
from myapp.views.dashboard.blueprint import dashboard_bp
from myapp.views.dashboard.clients import _matching_clients
from myapp.views.dashboard.filters import _normalise, _requested_date
from myapp.views.dashboard.sets import _route_clients, _selected_set_payload, _sets_payload
from sqlalchemy import func
from typing import Any

def _voivodeships() -> list[str]:
    rows = (
        db.session.query(Client.voivodeship)
        .filter(
            Client.voivodeship.isnot(None),
            func.trim(Client.voivodeship) != "",
            Client.service_jobs_visible_clause(),
        )
        .distinct()
        .all()
    )
    unique: dict[str, str] = {}
    for (value,) in rows:
        text = str(value or "").strip()
        if text:
            unique.setdefault(_normalise(text), text)
    return sorted(unique.values(), key=str.casefold)

def _pool_payload() -> tuple[dict[str, Any], int]:
    date_from = _requested_date("date_from", "od")
    date_to = _requested_date("date_to", "do")

    if date_from is not None and date_to is not None and date_to < date_from:
        raise ValueError("Data „do” nie może być wcześniejsza niż data „od”.")

    status = str(request.args.get("status") or "open").strip().lower()
    if status not in {"open", "completed", "all"}:
        status = "open"

    clients, missing = _matching_clients(
        date_from,
        date_to,
        status,
        str(request.args.get("voivodeship") or ""),
        str(request.args.get("county") or ""),
    )
    counties = sorted(
        {
            str(item["county"]).strip()
            for item in clients
            if str(item.get("county") or "").strip()
        },
        key=str.casefold,
    )

    return {
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "clients": clients,
        "counties": counties,
        "counts": {
            "total": len(clients),
            "on_map": sum(1 for item in clients if item["has_coordinates"]),
            "without_coordinates": missing,
            "free": sum(1 for item in clients if item["is_free"]),
        },
    }, 200

@dashboard_bp.route("/panel", endpoint="dashboard")
@login_required
def index():
    from myapp.views.statistics import overview

    return render_template(
        "dashboard.html",
        active_sets=_sets_payload(),
        overview=overview(),
        voivodeships=_voivodeships(),
    )

@dashboard_bp.route("/api/planner/pool")
@login_required
def api_planner_pool():
    try:
        payload, status_code = _pool_payload()
        return jsonify(payload), status_code
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

@dashboard_bp.route("/api/planner/set/<int:set_id>")
@login_required
def api_planner_set(set_id: int):
    service_set = db.session.get(ServiceSet, set_id)
    if not service_set:
        return jsonify({"error": "Wybrany zestaw nie istnieje."}), 404

    clients = _route_clients(service_set)
    unresolved = [
        {
            "client_id": item["client_id"],
            "name": item["name"],
            "raw_value_exists": item["coordinate_raw_present"],
            "source_client_ids": item["source_client_ids"],
        }
        for item in clients
        if not item["has_coordinates"]
    ]

    return jsonify(
        {
            "set": _selected_set_payload(service_set, clients),
            "route_clients": clients,
            "unresolved_clients": unresolved,
        }
    )

@dashboard_bp.route("/api/planner/data")
@login_required
def api_planner_data():
    try:
        pool, _ = _pool_payload()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    try:
        set_id = int(request.args.get("set_id") or 0)
    except TypeError, ValueError:
        set_id = 0

    route_clients: list[dict[str, Any]] = []
    selected_set: dict[str, Any] | None = None
    route_ids: set[int] = set()

    if set_id:
        service_set = db.session.get(ServiceSet, set_id)
        if not service_set:
            return jsonify({"error": "Wybrany zestaw nie istnieje."}), 404
        route_clients = _route_clients(service_set)
        route_ids = {int(item["client_id"]) for item in route_clients}
        selected_set = _selected_set_payload(service_set, route_clients)

    candidates = [
        item
        for item in pool["clients"]
        if item["has_coordinates"]
        and item["is_free"]
        and int(item["client_id"]) not in route_ids
    ]

    counts = {
        "total": pool["counts"]["total"],
        "on_map": pool["counts"]["on_map"],
        "without_coordinates": pool["counts"]["without_coordinates"],
        "free": pool["counts"]["free"],
        "pool_total": pool["counts"]["total"],
        "pool_on_map": pool["counts"]["on_map"],
        "pool_without_coordinates": pool["counts"]["without_coordinates"],
        "route_total": len(route_clients),
        "route_on_map": sum(1 for item in route_clients if item["has_coordinates"]),
    }

    return jsonify(
        {
            "mode": "set" if set_id else "pool",
            "date_from": pool["date_from"],
            "date_to": pool["date_to"],
            # Jedna kopia danych zamiast trzech identycznych tablic w JSON.
            "services": pool["clients"],
            "candidates": candidates,
            "route_clients": route_clients,
            "selected_set": selected_set,
            "counties": pool["counties"],
            "counts": counts,
        }
    )

@dashboard_bp.route("/api/planner/counties")
@login_required
def api_planner_counties():
    voivodeship = str(request.args.get("voivodeship") or "").strip()
    if not voivodeship:
        return jsonify({"counties": []})

    rows = (
        db.session.query(Client.voivodeship, Client.county)
        .filter(
            Client.county.isnot(None),
            func.trim(Client.county) != "",
            Client.service_jobs_visible_clause(),
        )
        .distinct()
        .all()
    )
    selected = _normalise(voivodeship)
    counties: dict[str, str] = {}
    for row_voivodeship, row_county in rows:
        if _normalise(row_voivodeship) != selected:
            continue
        county = str(row_county or "").strip()
        if county:
            counties.setdefault(_normalise(county), county)

    return jsonify({"counties": sorted(counties.values(), key=str.casefold)})

@dashboard_bp.route("/statystyki")
@login_required
def statistics():
    from myapp.views.statistics import statistics_page

    return statistics_page()

@dashboard_bp.route("/api/fuel-price")
@login_required
def fuel_price():
    from myapp.utils.fuel_prices import petrol_quote

    quote = petrol_quote()
    return jsonify(ok=quote is not None, quote=quote), 200 if quote else 503
