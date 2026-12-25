from datetime import date, datetime
from flask import flash, redirect, render_template, request, url_for
from flask_login import login_required
from myapp import db
from myapp.models import Client, ServiceJob
from myapp.utils.geocoding import geocode_address
from myapp.utils.postal_loader import dynamic_counties, dynamic_voivodeships
from myapp.utils.postal_resolution import address_from_form, normalize_postcode
from myapp.views.client_routes.blueprint import client_bp
from myapp.views.client_routes.queries import (
    _col_ascii_lower_no_prefix,
    _needle_ascii_lower_no_prefix,
    _root_voiv,
)
from sqlalchemy import or_
from zoneinfo import ZoneInfo

@client_bp.route("/add_client", methods=["GET", "POST"])
@login_required
def add_client():
    from myapp.models import GeoEntry
    from myapp.demo import demo_full

    if demo_full():
        flash("Demo mieści 10 klientów. Usuń jednego, aby dodać kolejnego.", "warning")
        return redirect(url_for("client.real_clients"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        phone2 = request.form.get("phone2", "").strip()
        phone3 = request.form.get("phone3", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        postal_code = request.form.get("postal_code", "").strip()
        county = request.form.get("county", "").strip()
        voivodeship = request.form.get("voivodeship", "").strip()
        description = request.form.get("description", "").strip()

        if voivodeship.lower().startswith("województwo "):
            voivodeship = voivodeship[12:].strip()

        try:
            address_fields = address_from_form(request.form)
        except ValueError as error:
            flash(str(error), "warning")
            return redirect(url_for("client.add_client"))
        postal_code, city = address_fields["postal_code"], address_fields["city"]
        county, voivodeship = address_fields["county"], address_fields["voivodeship"]

        last_service_str = request.form.get("last_service", "")
        try:
            last_service = (
                datetime.strptime(last_service_str, "%Y-%m-%d").date()
                if last_service_str
                else date.today()
            )
        except ValueError:
            flash("❌ Niepoprawny format daty (YYYY-MM-DD).", "danger")
            return redirect(url_for("client.add_client"))

        new_client = Client(
            name=name or None,
            phone=phone or None,
            phone2=phone2 or None,
            phone3=phone3 or None,
            email=email or None,
            address=address or None,
            city=city or None,
            postal_code=postal_code or None,
            county=county or None,
            voivodeship=voivodeship or None,
            description=description or None,
            last_service=last_service,
            service_interval=6,
        )

        full_address = f"{address}, {city}, {voivodeship}, Polska"
        coords = geocode_address(full_address)

        if coords:
            lat, lon, place_id = coords
            new_client.coordinates = f"{lat},{lon}"
            new_client.place_id = place_id

            geo = GeoEntry(name=name, latitude=lat, longitude=lon)
            db.session.add(geo)
        else:
            flash(
                "⚠️ Nie udało się zgeokodować adresu, klient zapisany bez współrzędnych.",
                "warning",
            )

        db.session.add(new_client)
        db.session.commit()

        flash("✅ Klient dodany. Teraz przypisz sprzęt.", "success")
        return redirect(url_for("client.assign_equipment", client_id=new_client.id))

    return render_template(
        "add_client.html",
        dynamic_counties=dynamic_counties,
        dynamic_voivodeships=dynamic_voivodeships,
    )

@client_bp.route("/edit_client/<int:client_id>", methods=["GET", "POST"])
@login_required
def edit_client(client_id):
    """
    Edycja istniejącego klienta. GET, formularz z danymi klienta,
    POST, zapis zmian i przekierowanie.
    """
    client = db.get_or_404(Client, client_id)

    if request.method == "POST":
        try:
            address_fields = address_from_form(request.form)
        except ValueError as error:
            flash(str(error), "warning")
            return redirect(url_for("client.edit_client", client_id=client.id))

        client.name = request.form.get("name", "").strip() or None
        client.phone = request.form.get("phone", "").strip() or None
        client.phone2 = request.form.get("phone2", "").strip() or None
        client.phone3 = request.form.get("phone3", "").strip() or None
        client.email = request.form.get("email", "").strip() or None
        client.address = request.form.get("address", "").strip() or None
        client.city = request.form.get("city", "").strip() or None
        client.postal_code = request.form.get("postal_code", "").strip() or None
        client.county = request.form.get("county", "").strip() or None

        voiv = request.form.get("voivodeship", "").strip()
        # usuń prefiks "Województwo " jeśli występuje
        if voiv.lower().startswith("województwo "):
            voiv = voiv[12:].strip()
        client.voivodeship = voiv or None

        for field, value in address_fields.items():
            setattr(client, field, value)

        client.status = request.form.get("status", "").strip() or client.status
        client.description = request.form.get("description", "").strip() or None

        # parsowanie daty last_service
        last_str = request.form.get("last_service", "")
        try:
            client.last_service = (
                datetime.strptime(last_str, "%Y-%m-%d").date() if last_str else date.today()
            )
        except ValueError:
            flash("❌ Niepoprawny format daty (YYYY-MM-DD).", "danger")
            return redirect(url_for("client.edit_client", client_id=client.id))

        db.session.commit()
        flash("✅ Zmiany klienta zapisane.", "success")
        return redirect(url_for("client.real_clients"))

    return render_template(
        "edit_client.html",
        client=client,
        dynamic_voivodeships=dynamic_voivodeships,
        dynamic_counties=dynamic_counties,
    )

@client_bp.route("/real_clients")
@login_required
def real_clients():
    q_name = request.args.get("q_name", "").strip()
    status_filter = request.args.get("status", "Aktywny").strip()
    woj_filter = request.args.get("voivodeship", "").strip()
    county_filter = request.args.get("county", "").strip()
    city_filter = request.args.get("city", "").strip()
    page = request.args.get("page", 1, type=int)

    from sqlalchemy import func
    from datetime import date

    sort = request.args.get("sort", "").strip()
    allowed_sorts = {
        "added_newest",
        "purchase_newest",
        "purchase_oldest",
        "first_newest",
        "first_oldest",
        "city_asc",
        "city_desc",
        "name",
    }
    if sort not in allowed_sorts:
        sort = {"asc": "city_asc", "desc": "city_desc"}.get(request.args.get("city_sort")) or {
            "oldest": "purchase_oldest"
        }.get(request.args.get("last_service_sort"), "added_newest")
    first_from = request.args.get("first_from", "").strip()
    first_to = request.args.get("first_to", "").strip()
    try:
        if first_from:
            start = date.fromisoformat(first_from)
        else:
            start = None
        if first_to:
            end = date.fromisoformat(first_to)
        else:
            end = None
        if start and end and start > end:
            raise ValueError()
    except ValueError:
        flash("Podaj poprawny zakres dat pierwszego serwisu.", "warning")
        return redirect(url_for("client.real_clients", sort=sort))
    first_dates = (
        db.session.query(
            ServiceJob.client_id.label("client_id"),
            func.min(ServiceJob.scheduled_date).label("first_date"),
        )
        .group_by(ServiceJob.client_id)
        .subquery()
    )
    q = Client.query.outerjoin(first_dates, first_dates.c.client_id == Client.id)
    if start:
        q = q.filter(first_dates.c.first_date >= start)
    if end:
        q = q.filter(first_dates.c.first_date <= end)
    if q_name:
        code_query = normalize_postcode(q_name)
        q = q.filter(
            or_(
                Client.name.ilike(f"%{q_name}%"),
                func.regexp_replace(Client.postal_code, "[^0-9]", "", "g")
                == code_query.replace("-", ""),
            )
            if code_query
            else Client.name.ilike(f"%{q_name}%")
        )
    if status_filter and status_filter.lower() not in {"wszyscy", "all"}:
        q = q.filter(Client.status == status_filter)

    # klucz: zdejmujemy prefiksy + ogonki i dopuszczamy „-skie/-ska”
    if woj_filter:
        w_norm = _needle_ascii_lower_no_prefix(woj_filter)  # np. "malopolskie"
        w_root = _root_voiv(woj_filter)  # rdzeń "malopol"
        q = q.filter(
            _col_ascii_lower_no_prefix(Client.voivodeship).like(f"%{w_norm}%")
            | _col_ascii_lower_no_prefix(Client.voivodeship).like(f"%{w_root}%")
        )

    if county_filter:
        k = _needle_ascii_lower_no_prefix(county_filter)
        q = q.filter(_col_ascii_lower_no_prefix(Client.county).like(f"%{k}%"))

    if city_filter:
        c = _needle_ascii_lower_no_prefix(city_filter)
        q = q.filter(_col_ascii_lower_no_prefix(Client.city).like(f"%{c}%"))

    order = {
        "added_newest": Client.created_at.desc().nullslast(),
        "purchase_newest": first_dates.c.first_date.desc().nullslast(),
        "purchase_oldest": first_dates.c.first_date.asc().nullslast(),
        "first_newest": first_dates.c.first_date.desc().nullslast(),
        "first_oldest": first_dates.c.first_date.asc().nullslast(),
        "city_asc": func.lower(Client.city).asc().nullslast(),
        "city_desc": func.lower(Client.city).desc().nullslast(),
        "name": func.lower(Client.name).asc().nullslast(),
    }[sort]
    pagination = q.order_by(
        order, func.lower(Client.name).asc().nullslast(), Client.id
    ).paginate(page=max(page, 1), per_page=100, error_out=False)

    page_client_ids = [client.id for client in pagination.items]
    first_equipment_dates = (
        dict(
            db.session.query(first_dates.c.client_id, first_dates.c.first_date)
            .filter(first_dates.c.client_id.in_(page_client_ids))
            .all()
        )
        if page_client_ids
        else {}
    )

    statuses = ["Wszyscy"] + sorted(
        {
            (row[0] or "").strip()
            for row in db.session.query(Client.status).distinct()
            if (row[0] or "").strip()
        }
    )
    voivodeships = dynamic_voivodeships
    from myapp.utils.postal_loader import df_postal

    counties = (
        sorted(
            df_postal[df_postal["Województwo"] == (woj_filter or "").strip().title()]["Powiat"]
            .dropna()
            .unique()
            .tolist()
        )
        if woj_filter
        else []
    )

    return render_template(
        "real_clients.html",
        display_timezone=ZoneInfo("Europe/Warsaw"),
        first_equipment_dates=first_equipment_dates,
        pagination=pagination,
        statuses=statuses,
        voivodeships=voivodeships,
        counties=counties,
        filters={
            "q_name": q_name,
            "status": status_filter,
            "voivodeship": woj_filter,
            "county": county_filter,
            "city": city_filter,
            "sort": sort,
            "first_from": first_from,
            "first_to": first_to,
        },
    )

@client_bp.route("/delete_client/<int:client_id>", methods=["POST"])
@login_required
def delete_client(client_id):
    """
    Usuwa klienta z bazy.
    """
    client = db.get_or_404(Client, client_id)
    name = client.name

    # usuń klienta
    db.session.delete(client)
    db.session.commit()

    flash(f"✅ Klient „{name}” został usunięty.", "success")
    return redirect(url_for("client.real_clients"))
