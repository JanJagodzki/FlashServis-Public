from datetime import datetime
from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from myapp import db
from myapp.models import (
    Client,
    Equipment,
    EquipmentTemplate,
    ServiceDescription,
    TemplateDescription,
)
from myapp.views.client_routes.blueprint import client_bp

@client_bp.route("/assign_equipment/<int:client_id>", methods=["GET", "POST"])
@login_required
def assign_equipment(client_id: int):
    """
    • GET  → formularz „Przypisz / edytuj sprzęt”
    • POST → dodawanie nowego lub edycja istniejącego sprzętu
    """
    client = db.get_or_404(Client, client_id)
    all_equipment = Equipment.query.filter_by(client_id=client.id).all()

    if request.method == "POST":
        # , 1. odczyt i walidacja danych z formularza
        last_str = request.form.get("last_service", "").strip()
        eq_id_raw = request.form.get("equipment_id", "").strip()
        if eq_id_raw:
            equipment_id = int(eq_id_raw)
        else:
            equipment_id = None

        model_name = request.form.get("model_name", "").strip()
        eq_type = request.form.get("eq_type", "").strip()
        extra_desc = request.form.get("description", "").strip()
        service_notes = request.form.get("service_notes", "").strip()

        names = request.form.getlist("schemat_name[]")
        prices = request.form.getlist("schemat_price[]")
        intervals = request.form.getlist("schemat_interval[]")

        plan_flags = request.form.getlist("plan_service[]")  # „✓” w tabeli
        plan_dates = request.form.getlist("suggested_date[]")  # podpowiedź daty
        from myapp.utils.equipment_forms import validate_equipment_form, update_descriptions

        try:
            selected_main_indices = validate_equipment_form(
                request.form, names, prices, intervals
            )
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return redirect(url_for(".assign_equipment", client_id=client.id))

        # , 1a. aktualizacja daty ostatniego serwisu klienta
        if last_str:
            try:
                client.last_service = datetime.strptime(last_str, "%Y-%m-%d").date()
                db.session.add(client)
            except ValueError:
                flash("❌ Niepoprawny format daty.", "danger")

        if not model_name:
            flash("⚠️ Podaj nazwę urządzenia.", "warning")
            return redirect(url_for(".assign_equipment", client_id=client.id))

        if equipment_id:
            eq = (
                Equipment.query.filter_by(id=equipment_id, client_id=client.id)
                .with_for_update()
                .first_or_404()
            )
            eq.name = model_name
            eq.eq_type = eq_type
            eq.description = extra_desc
            try:
                desc_ids = update_descriptions(
                    eq, names, prices, intervals, request.form.getlist("schemat_id[]")
                )
            except ValueError as exc:
                db.session.rollback()
                flash(str(exc), "danger")
                return redirect(url_for(".assign_equipment", client_id=client.id))

            # d) zaktualizuj (opcjonalne) tickety
            _schedule_jobs(
                client_id=client.id,
                equipment_id=eq.id,
                names=names,
                intervals=intervals,
                desc_ids=desc_ids,
                prices=prices,
                plan_flags=plan_flags,
                plan_dates=plan_dates,
                service_notes=None,
                selected_main_indices=selected_main_indices,  # existing visits are retained
            )

            db.session.commit()
            flash(
                "✅ Sprzęt zaktualizowany. Istniejące wizyty i ich terminy zostały zachowane.",
                "success",
            )
            return redirect(url_for(".assign_equipment", client_id=client.id))

        main_price = float(prices[0] or 0)
        main_interval = int(intervals[0] or 6)

        new_eq = Equipment(
            client_id=client.id,
            name=model_name,
            eq_type=eq_type,
            service_general=True,
            service_general_cost=main_price,
            service_interval=main_interval,
            **({"description": extra_desc} if hasattr(Equipment, "description") else {}),
        )
        db.session.add(new_eq)
        db.session.flush()  # potrzebujemy new_eq.id

        # b) opisy serwisowe (zawsze, bez żadnych warunków)
        _create_service_descriptions(
            client_id=client.id,
            equipment_id=new_eq.id,
            names=names,
            prices=prices,
            intervals=intervals,
        )

        # c) szablon sprzętu (EquipmentTemplate)
        _upsert_equipment_template(
            name=model_name, eq_type=eq_type, names=names, prices=prices, intervals=intervals
        )

        # d) planowanie (lokalne lub „global service”)
        if request.form.get("global_service"):
            schedule_for_eq = new_eq.id
        else:
            schedule_for_eq = None  # tylko checkboxy z „Dodaj” => indywidualne daty

        _schedule_jobs(
            client_id=client.id,
            equipment_id=new_eq.id,
            names=names,
            intervals=intervals,
            desc_ids=None,  # odszukamy wewnątrz
            prices=prices,
            plan_flags=plan_flags,
            plan_dates=plan_dates,
            service_notes=service_notes or None,
            force_eq_id=schedule_for_eq,
            selected_main_indices=selected_main_indices,
        )

        db.session.commit()
        flash("✅ Sprzęt, schematy i terminy serwisów zapisane.", "success")
        return redirect(url_for(".assign_equipment", client_id=client.id))

    service_descriptions = ServiceDescription.query.filter_by(client_id=client.id).all()
    return render_template(
        "assign_equipment.html",
        client=client,
        all_equipment=all_equipment,
        service_descriptions=service_descriptions,
    )

def _create_service_descriptions(
    *, client_id: int, equipment_id: int, names, prices, intervals
) -> list[int]:
    """Tworzy ServiceDescription tylko dla wierszy z formularza.
    „Filtry” dokładamy automatycznie TYLKO gdy NIE ma ich w formularzu."""
    form_names = {(n or "").strip().upper() for n in names}
    desc_ids: list[int] = []

    for name, price, inter in zip(names, prices, intervals):
        n = (name or "").strip()
        if inter:
            iv = int(inter)
        else:
            iv = None

        desc = ServiceDescription(
            client_id=client_id,
            equipment_id=equipment_id,
            name=n,
            price=float(price or 0),
            interval=iv,
        )
        db.session.add(desc)
        db.session.flush()
        desc_ids.append(desc.id)

        # ewentualne „filtry”, tylko jeśli użytkownik ich nie podał
        n_lc = n.lower()
        if n_lc == "serwis całkowity":
            extras = ("WYMIANA FILTRA DOLNEGO", "WYMIANA FILTRA GÓRNEGO")
        elif n_lc == "serwis dolny":
            extras = ("WYMIANA FILTRA DOLNEGO",)
        else:
            extras = ()

        for filt in extras:
            if filt.upper() in form_names:
                continue  # będzie zapisany z formularza, nie duplikujemy
            exists = ServiceDescription.query.filter_by(
                equipment_id=equipment_id, name=filt
            ).first()
            if not exists:
                db.session.add(
                    ServiceDescription(
                        client_id=client_id,
                        equipment_id=equipment_id,
                        name=filt,
                        price=0.0,
                        interval=iv,
                    )
                )

    return desc_ids

def _schedule_jobs(
    *,
    client_id: int,
    equipment_id: int,
    desc_ids,
    names,
    intervals,
    prices,
    plan_flags,
    plan_dates,
    service_notes=None,
    force_eq_id=None,
    selected_main_indices=None,
):
    from myapp.models import ServiceJob, ServiceLine, ServiceDescription
    from datetime import date
    from dateutil.relativedelta import relativedelta

    # Zbuduj mapę nazw -> id i pełną listę desc
    if desc_ids is None:
        descs = (
            ServiceDescription.query.filter_by(equipment_id=equipment_id)
            .order_by(ServiceDescription.id)
            .all()
        )
        id_map = {d.name: d.id for d in descs}
        desc_ids = [id_map.get(n) for n in names]
    else:
        descs = (
            ServiceDescription.query.filter_by(equipment_id=equipment_id)
            .order_by(ServiceDescription.id)
            .all()
        )

    # Indeksy tylko „głównych” wierszy (nie zaczynających się od "WYMIANA FILTRA")
    main_positions = [
        i
        for i, n in enumerate(names)
        if not (n or "").strip().lower().startswith("wymiana filtra")
    ]

    # Iteracja po checkboxach (1 checkbox = 1 „główny” serwis)
    for main_idx, flag, d_str in zip(selected_main_indices or [], plan_flags, plan_dates):
        if not flag and force_eq_id is None:
            continue

        real_idx = main_positions[main_idx]  # właściwy indeks w names/prices/desc_ids

        # Data harmonogramu
        try:
            if d_str:
                d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
            else:
                d_obj = None
        except ValueError:
            d_obj = None
        if d_obj is None:
            interval = int(intervals[real_idx] or 6)
            d_obj = date.today() + relativedelta(months=interval)

        # Unikaj duplikatów
        exists = ServiceJob.query.filter_by(
            client_id=client_id,
            equipment_id=equipment_id,
            scheduled_date=d_obj,
            completed=False,
        ).first()
        if exists:
            continue

        sel_desc_id = desc_ids[real_idx]
        sel_desc = db.session.get(ServiceDescription, sel_desc_id)

        # Utwórz job z ceną z formularza / opisu
        base_price = float(prices[real_idx] or (sel_desc.price or 0))
        new_job = ServiceJob(
            client_id=client_id,
            equipment_id=equipment_id,
            scheduled_date=d_obj,
            notes=service_notes,
            cost=base_price,
            completed=False,
            service_description_id=sel_desc_id,
        )
        db.session.add(new_job)
        db.session.flush()  # potrzebne do new_job.id

        # 1) Pozycja główna
        db.session.add(ServiceLine(job_id=new_job.id, name=sel_desc.name, price=base_price))

        # 2) Dzieci „WYMIANA FILTRA …” występujące po głównym (aż do kolejnego „głównego”)
        after_parent = False
        subtotal = base_price
        for d in descs:
            if d.id == sel_desc.id:
                after_parent = True
                continue
            if not after_parent:
                continue
            # dopóki są filtry, dokładamy
            if d.name.lower().startswith("wymiana filtra"):
                price = float(d.price or 0)
                db.session.add(ServiceLine(job_id=new_job.id, name=d.name, price=price))
                subtotal += price
            else:
                break  # kolejny „główny”, koniec grupy

        # 3) Ustaw koszt joba na sumę pozycji
        new_job.cost = subtotal

def _upsert_equipment_template(*, name: str, eq_type: str, names, prices, intervals):
    """
    Nadpisuje / tworzy `EquipmentTemplate` oraz jego `TemplateDescription`.
    """
    tmpl = EquipmentTemplate.query.filter_by(name=name).first()
    if not tmpl:
        tmpl = EquipmentTemplate(name=name, eq_type=eq_type)
        db.session.add(tmpl)
        db.session.flush()

    # kasujemy stare opisy i dodajemy aktualne
    TemplateDescription.query.filter_by(template_id=tmpl.id).delete()

    for n, p, inter in zip(names, prices, intervals):
        tmpl.descriptions.append(
            TemplateDescription(
                name=n, price=float(p or 0), interval=int(inter) if inter else None
            )
        )

@client_bp.route("/equipment_templates_json")
@login_required
def equipment_templates_json():
    from myapp.models import EquipmentTemplate

    templates = EquipmentTemplate.query.all()

    data = []
    for t in templates:
        data.append(
            {
                "id": t.id,
                "name": t.name,
                "eq_type": t.eq_type,
                "descs": [
                    {"name": d.name, "price": float(d.price), "interval": d.interval}
                    for d in t.descriptions
                ],
            }
        )
    return jsonify(data)  # zawsze HTTP 200, nawet gdy data == []

@client_bp.route("/equipment/<int:equipment_id>/json")
@login_required
def equipment_json(equipment_id: int):
    """
    Zwraca strukturę JSON z danymi pojedynczego urządzenia oraz
    jego (wyłącznie jego!) schematami serwisowymi.
    """
    from myapp.models import Equipment, ServiceDescription

    eq = db.get_or_404(Equipment, equipment_id)

    schematy = (
        ServiceDescription.query.filter_by(equipment_id=eq.id)
        .order_by(ServiceDescription.id)
        .all()
    )

    return jsonify(
        {
            "id": eq.id,
            "name": eq.name,
            "eq_type": eq.eq_type,
            "description": getattr(eq, "description", "") or "",
            "last_service": (
                eq.client.last_service.isoformat() if eq.client.last_service else ""
            ),
            "schematy": [
                {
                    "id": s.id,
                    "name": s.name,
                    "price": float(s.price or 0),
                    "interval": s.interval,
                    # jeśli masz np. s.next_date w modelu, możesz dodać tu kolumnę
                }
                for s in schematy
            ],
        }
    )

@client_bp.route("/equipment/<int:equipment_id>/delete", methods=["POST"])
@login_required
def delete_equipment(equipment_id: int):
    from myapp.models import Equipment, ServiceJob

    eq = db.get_or_404(Equipment, equipment_id)
    client_id = eq.client_id

    # 1) usuń tickety związane z tym urządzeniem
    ServiceJob.query.filter_by(equipment_id=eq.id).delete(synchronize_session=False)

    # 2) usuń urządzenie (opis schematów poleci kaskadowo)
    db.session.delete(eq)
    db.session.commit()

    flash("Usunięto urządzenie wraz z powiązanymi wpisami serwisowymi.", "success")
    return redirect(url_for(".assign_equipment", client_id=client_id))
