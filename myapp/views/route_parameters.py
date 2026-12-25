"""Dane formularza i zapis planu wizyt."""

import math
from datetime import date, time

def minute(value):
    parsed = time.fromisoformat(value)
    return parsed.hour * 60 + parsed.minute

def clock(value):
    return f"{int(value) // 60:02d}:{int(value) % 60:02d}"

def parse_parameters(form, day):
    try:
        p = {
            k: (form.get(k) or "").strip()
            for k in [
                "day",
                "due_to",
                "start",
                "finish",
                "region",
                "county",
                "name",
                "priority",
                "origin_address",
                "origin_choice",
            ]
        }
        p["day"] = date.fromisoformat(p["day"]).isoformat()
        p["due_to"] = date.fromisoformat(p["due_to"]).isoformat()
        if date.fromisoformat(p["day"]) < day:
            raise ValueError()
        if not 0 <= minute(p["start"]) < minute(p["finish"]) <= 1439:
            raise ValueError()
        raw = (form.get("visits") or "").strip()
        p["visits"] = int(raw) if raw else None
        if p["visits"] is not None and p["visits"] < 1:
            raise ValueError()
        for key, lo, hi in [("duration", 10, 240), ("buffer", 0, 120)]:
            p[key] = int(form.get(key, ""))
            if not lo <= p[key] <= hi:
                raise ValueError()
        for key in ("radius", "max_km", "outside_km", "near_clients_km", "fuel_l100"):
            raw = (form.get(key) or "").strip().replace(",", ".")
            p[key] = float(raw) if raw else None
            if p[key] is not None and (not math.isfinite(p[key]) or p[key] < 0):
                raise ValueError()
        if p["priority"] not in ("", "nearest", "oldest"):
            raise ValueError()
        if not 3 <= len(p["origin_address"]) <= 200:
            raise ValueError()
        p["name"] = p["name"][:100] or f"Zestaw {p['day']}"
        if len(p["region"]) > 100 or len(p["county"]) > 100:
            raise ValueError()
        return p
    except ValueError, TypeError:
        raise ValueError(
            "Sprawdź daty, godziny i limity. Dzień zestawu nie może być w przeszłości."
        )

def snapshot(job):
    c = job.client
    return [
        job.id,
        job.client_id,
        job.equipment_id,
        job.scheduled_date.isoformat(),
        job.completed,
        job.set_id,
        job.visit_scheduled,
        str(job.start_time),
        str(job.end_time),
        c.coordinates,
        c.status,
        c.address,
        c.city,
        c.voivodeship,
        c.county,
        c.parent_id,
    ]

def eligible_client(client):
    seen = set()
    while client is not None:
        if client.id in seen or (client.status or "").strip().casefold() != "aktywny":
            return False
        seen.add(client.id)
        client = client.parent
    return True

def plan_payload(result):
    return dict(
        version=1,
        origin=result["origin"],
        km=result["km"],
        fuel_quote=result["fuel_quote"],
        fuel_cost=result["fuel_cost"],
        days=[
            dict(
                date=d["date"],
                label=d["label"],
                km=d["km"],
                back_km=d["back_km"],
                return_time=d["return_time"],
                stops=[
                    dict(
                        job_ids=[j.id for j in stop["jobs"]],
                        client_id=stop["client"].id,
                        arrival=stop["arrival"],
                        departure=stop["departure"],
                        km=stop["km"],
                    )
                    for stop in d["stops"]
                ],
            )
            for d in result["days"]
        ],
    )
