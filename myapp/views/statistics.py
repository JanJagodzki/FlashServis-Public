from datetime import date, timedelta
from collections import Counter, defaultdict
from flask import request, render_template, abort
from sqlalchemy import func
from myapp import db
from myapp.models import Client, ServiceJob, ServiceSet

def overview():
    from myapp.views.auto_sets import today
    from myapp.views.client_routes.queries import filtered_service_jobs

    day = today()
    base = filtered_service_jobs().filter(ServiceJob.completed.is_(False))
    return dict(
        today=base.filter(ServiceJob.scheduled_date == day).count(),
        overdue=base.filter(ServiceJob.scheduled_date < day).count(),
        next_week=base.filter(
            ServiceJob.scheduled_date.between(day, day + timedelta(days=6))
        ).count(),
        active_sets=ServiceSet.query.filter(ServiceSet.is_complete.is_(False)).count(),
    )

def statistics_page():
    from myapp.views.auto_sets import today
    from myapp.views.client_routes.queries import (
        filtered_service_jobs,
        _needle_ascii_lower_no_prefix,
    )
    import calendar

    day = today()
    first = day.replace(day=1)
    last = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    try:
        start = date.fromisoformat(request.args.get("date_from") or str(first))
        end = date.fromisoformat(request.args.get("date_to") or str(last))
        if start > end or (end - start).days > 366:
            raise ValueError()
    except ValueError:
        abort(400, description="Wybierz poprawny zakres do 367 dni.")
    rows = (
        filtered_service_jobs(date_from_text=str(start), date_to_text=str(end))
        .with_entities(
            ServiceJob.id,
            ServiceJob.client_id,
            ServiceJob.scheduled_date,
            ServiceJob.completed,
            ServiceJob.set_id,
            ServiceJob.visit_scheduled,
            ServiceJob.start_time,
            ServiceJob.end_time,
            Client.voivodeship,
            Client.coordinates,
        )
        .all()
    )
    counts = Counter()
    daily = defaultdict(Counter)
    regions = defaultdict(Counter)
    clients = set()
    missing = set()
    from myapp.views.dashboard.coordinates import _parse_coordinates

    for row in rows:
        clients.add(row.client_id)
        if not _parse_coordinates(row.coordinates):
            missing.add(row.client_id)
        if row.completed:
            status = "completed"
        elif row.set_id is not None:
            status = "assigned"
        elif row.start_time is not None or row.end_time is not None:
            status = "started"
        elif row.visit_scheduled:
            status = "booked"
        else:
            status = "available"
        counts[status] += 1
        daily[row.scheduled_date]["total"] += 1
        daily[row.scheduled_date]["completed"] += bool(row.completed)
        region = _needle_ascii_lower_no_prefix(row.voivodeship) or "brak województwa"
        regions[region]["total"] += 1
        regions[region]["completed"] += bool(row.completed)
        regions[region]["available"] += status == "available"
    total = len(rows)
    timeline = []
    step = 7 if (end - start).days > 45 else 1
    cursor = start
    while cursor <= end:
        bucket = [
            daily[cursor + timedelta(days=i)]
            for i in range(step)
            if cursor + timedelta(days=i) <= end
        ]
        timeline.append(
            dict(
                label=cursor.strftime("%d.%m"),
                total=sum(x["total"] for x in bucket),
                completed=sum(x["completed"] for x in bucket),
            )
        )
        cursor += timedelta(days=step)
    peak = max([x["total"] for x in timeline] + [1])
    sets = (
        ServiceSet.query.filter(
            ServiceSet.is_complete.is_(False), ServiceSet.execution_date >= day
        )
        .order_by(ServiceSet.execution_date, ServiceSet.id)
        .limit(6)
        .all()
    )
    names = [
        "Dolnośląskie",
        "Kujawsko-pomorskie",
        "Lubelskie",
        "Lubuskie",
        "Łódzkie",
        "Małopolskie",
        "Mazowieckie",
        "Opolskie",
        "Podkarpackie",
        "Podlaskie",
        "Pomorskie",
        "Śląskie",
        "Świętokrzyskie",
        "Warmińsko-mazurskie",
        "Wielkopolskie",
        "Zachodniopomorskie",
    ]
    return render_template(
        "statistics.html",
        region_labels={_needle_ascii_lower_no_prefix(n): n for n in names},
        date_from=start,
        date_to=end,
        counts=counts,
        total=total,
        client_count=len(clients),
        missing=len(missing),
        rate=round(counts["completed"] / total * 100) if total else 0,
        timeline=timeline,
        peak=peak,
        weekly=step == 7,
        regions=sorted(regions.items(), key=lambda item: (-item[1]["total"], item[0])),
        overview=overview(),
        sets=sets,
    )
