from flask import render_template, send_file
from flask_login import login_required
from io import BytesIO
from myapp.models import Client, ServiceDescription, ServiceJob, ServiceSet, db
from myapp.views.zestawy_routes.blueprint import zestawy_bp
from myapp.views.zestawy_routes.fonts import _register_pl_fonts
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

def _service_label(job):

    if job.service_lines:
        names = [sl.name for sl in job.service_lines]
        first, rest = (names[0], names[1:]) if names else ("Serwis", [])
        txt = f"1 x {first}"
        if rest:
            txt += "<br/>" + " / ".join(rest)
        return txt

    # 2) inaczej odtwórz z opisu + „WYMIANA FILTRA …” po nim
    descs = (
        ServiceDescription.query.filter_by(equipment_id=job.equipment_id)
        .order_by(ServiceDescription.id)
        .all()
    )
    parent = job.service_desc
    if parent and parent.name.lower().startswith("wymiana filtra"):
        for d in reversed([x for x in descs if x.id < parent.id]):
            if not d.name.lower().startswith("wymiana filtra"):
                parent = d
                break
    group = []
    if parent:
        group.append(parent)
        after = False
        for d in descs:
            if d.id == parent.id:
                after = True
                continue
            if not after:
                continue
            if d.name.lower().startswith("wymiana filtra"):
                group.append(d)
            else:
                break
    if group:
        first = group[0].name
        rest = [g.name for g in group[1:]]
        txt = f"1 x {first}"
        if rest:
            txt += "<br/>" + " / ".join(rest)
        return txt

    # 3) totalny fallback
    return f"1 x {job.equipment.name or 'Serwis'}"

@zestawy_bp.route("/zestawy/<int:set_id>/druk_kp")
@login_required
def druk_kp(set_id: int):
    s = db.get_or_404(ServiceSet, set_id)
    rows = (
        db.session.query(ServiceJob, Client)
        .join(Client, Client.id == ServiceJob.client_id)
        .filter(ServiceJob.set_id == set_id)
        .order_by(
            ServiceJob.kp_order.asc().nullslast(),
            ServiceJob.scheduled_date.asc().nullslast(),
            Client.name.asc(),
        )
        .all()
    )
    from flask import session
    import secrets

    csrf = session.setdefault("_auto_set_csrf", secrets.token_urlsafe(24))
    from myapp.views.saved_plan import saved_plan

    plan, planned_jobs = saved_plan(s.id, [j for j, c in rows])
    return render_template(
        "druk_kp.html",
        service_set=s,
        rows=rows,
        route_csrf=csrf,
        route_plan=plan,
        planned_jobs=planned_jobs,
    )

@zestawy_bp.route("/zestawy/<int:set_id>/druk_lista.pdf")
@login_required
def druk_lista_pdf(set_id: int):
    from myapp.models import db, ServiceSet, ServiceJob, Client

    # Czcionki PL
    _register_pl_fonts()

    s = db.get_or_404(ServiceSet, set_id)

    pairs = (
        db.session.query(ServiceJob, Client)
        .join(Client, Client.id == ServiceJob.client_id)
        .filter(
            ServiceJob.set_id == set_id,
        )
        .order_by(
            ServiceJob.kp_order.asc().nullslast(),
            ServiceJob.scheduled_date.asc().nullslast(),
            Client.name.asc(),
        )
        .all()
    )

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )

    styles = getSampleStyleSheet()
    N = ParagraphStyle("N", parent=styles["Normal"], fontName="DejaVu", fontSize=9, leading=11)
    B = ParagraphStyle("B", parent=N, fontName="DejaVu-Bold")
    T = ParagraphStyle("T", parent=B, fontSize=12, leading=14)  # tytuł

    # , , , Nagłówek z datą zestawu, , ,
    title = Paragraph(f"Lista serwisów, {s.name}", T)
    datep = Paragraph(f"Data zestawu: {s.execution_date or ''}", N)
    spacer = Spacer(1, 6 * mm)

    # , , , Tabela, , ,
    data = [
        [
            Paragraph("Lp.", B),
            Paragraph("Towar / Usługa", B),
            Paragraph("Klient", B),
            Paragraph("Telefon", B),
            Paragraph("Data serwisu", B),
            Paragraph("Koszt", B),
            Paragraph("Uwagi", B),
        ]
    ]

    for i, (job, c) in enumerate(pairs, start=1):
        label = Paragraph(_service_label(job), N)
        klient = Paragraph(
            f"{c.name}<br/>{(c.postal_code or '')} {(c.city or '')}<br/>{c.address or ''}", N
        )
        tel = Paragraph(c.phone or "", N)

        if job.scheduled_date:
            date_str = job.scheduled_date.strftime("%Y-%m-%d")
        else:
            date_str = ""
        if job.start_time:
            h1 = job.start_time.strftime("%H:%M")
        else:
            h1 = ""
        if job.end_time:
            h2 = job.end_time.strftime("%H:%M")
        else:
            h2 = ""
        if h1 or h2:
            date_str += f"<br/>{h1 or 'brak'} - {h2 or 'brak'}"

        koszt = Paragraph(f"{float(job.cost or 0):.2f} PLN", N)
        uwagi = Paragraph(job.notes or "", N)

        data.append(
            [Paragraph(str(i), N), label, klient, tel, Paragraph(date_str, N), koszt, uwagi]
        )

    # szerokości kolumn: więcej miejsca na „Towar/Usługa” i „Uwagi”
    col_widths = [12 * mm, 75 * mm, 64 * mm, 28 * mm, 36 * mm, 24 * mm, None]
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.75, colors.black),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (3, 1), (3, -1), "CENTER"),
                ("ALIGN", (4, 1), (4, -1), "CENTER"),
                ("ALIGN", (5, 1), (5, -1), "RIGHT"),
            ]
        )
    )

    doc.build([title, datep, spacer, tbl])
    buf.seek(0)

    fname = f"Lista_{(s.execution_date or '')}_{s.name}.pdf".replace(" ", "_")
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=fname)
