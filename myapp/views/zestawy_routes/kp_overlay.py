from datetime import date
from decimal import Decimal
from flask import current_app, send_file
from flask_login import login_required
from io import BytesIO
from myapp.views.zestawy_routes.blueprint import zestawy_bp
from myapp.views.zestawy_routes.fonts import _register_pl_fonts
from myapp.views.zestawy_routes.kp_lines import _kp_decimal
from myapp.views.zestawy_routes.money_words import _slownie_kwota
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, TableStyle
from types import SimpleNamespace

def _kp_template_path():

    base = Path(current_app.root_path)
    for p in [
        base / "static" / "pdf" / "templatka na KP.pdf",
        base / "static" / "templatka na KP.pdf",
        base / "templatka na KP.pdf",
    ]:
        if p.exists():
            return str(p)
    raise FileNotFoundError("Nie znaleziono pliku 'templatka na KP.pdf'")

def _draw_kp_page(job, client, lines, issue_date: str) -> BytesIO:
    """Zwraca bufor z 1-stronicowym overlayem pod A4 (oryginał + kopia)."""
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle("KP")
    c.setFont("DejaVu", 9)

    page_w, page_h = A4
    x_left = 13 * mm  # lewy margines sekcji
    date_x_right = 190 * mm  # PRAWA krawędź pola daty
    phone_block_x_right = 190 * mm  # PRAWA krawędź pola telefon/godziny
    price_x_right = 184 * mm  # PRAWA krawędź kolumny „Kwota” w wierszach
    row_h = 6.8 * mm

    def section(top_y: float):
        # Data wystawienia (przy napisie w szablonie), górna linia
        c.setFont(
            "DejaVu-Bold"
            if "DejaVu-Bold" in pdfmetrics.getRegisteredFontNames()
            else "DejaVu",
            9.5,
        )
        c.drawRightString(date_x_right, top_y - 12 * mm, issue_date)
        c.setFont("DejaVu", 9)

        # Wpłacający, 3 linie
        y = top_y - 22 * mm
        c.drawString(x_left + 8 * mm, y, (client.name or "").upper())
        y -= 5.2 * mm
        c.drawString(x_left + 8 * mm, y, (client.address or "").upper())
        y -= 5.2 * mm
        c.drawString(
            x_left + 8 * mm,
            y,
            f"{(client.postal_code or '').upper()} {(client.city or '').upper()}",
        )

        # Prawy górny róg: telefon + godziny
        tel = (client.phone or "").replace(" ", "")
        c.drawRightString(phone_block_x_right, top_y - 22 * mm, tel)
        if job.start_time:
            h1 = job.start_time.strftime("%H:%M")
        else:
            h1 = "--:--"
        if job.end_time:
            h2 = job.end_time.strftime("%H:%M")
        else:
            h2 = "--:--"
        c.drawRightString(phone_block_x_right, top_y - 27.2 * mm, f"od {h1} do {h2}")

        # „za co”, tylko pozycje z ceną > 0
        start_y = top_y - 52 * mm
        used = 0
        total = Decimal("0.00")
        for sl in lines:
            if sl.price is not None:
                price = Decimal(str(sl.price)).quantize(Decimal("0.01"))
            else:
                price = Decimal("0.00")
            if price == 0:
                continue
            y = start_y - used * row_h
            c.drawString(x_left + 8 * mm, y, sl.name)
            c.drawRightString(price_x_right, y, str(price).replace(".", ","))
            total += price
            used += 1
            if used >= 6:
                break  # liczba wierszy, żeby nie wyjść poza kratki

        # „Razem” (prawa komórka)
        sum_y = start_y - max(1, used) * row_h - 3 * mm
        c.setFont(
            "DejaVu-Bold"
            if "DejaVu-Bold" in pdfmetrics.getRegisteredFontNames()
            else "DejaVu",
            10,
        )
        c.drawRightString(
            price_x_right, sum_y, str(total.quantize(Decimal("0.01"))).replace(".", ",")
        )

        # „Słownie”
        c.setFont("DejaVu", 9)
        c.drawString(x_left + 30 * mm, sum_y - 10 * mm, _slownie_kwota(total))
        return total

    # GÓRA, ORYGINAŁ
    section(page_h - 10 * mm)
    # DÓŁ, KOPIA
    section(page_h / 2 - 5 * mm)

    c.save()
    buf.seek(0)
    return buf

def _kp_overflow_appendix(job, client, lines, issue_date):
    """Detailed attachment to the original and copy, not a second payment."""
    from xml.sax.saxutils import escape
    from reportlab.platypus import PageBreak, LongTable

    buf = BytesIO()
    document = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "KPAppendix", parent=styles["BodyText"], fontName="DejaVu", fontSize=9, leading=12
    )
    heading = ParagraphStyle("KPAppendixHeading", parent=body, fontSize=14, leading=18)
    total = sum((_kp_decimal(line.price) for line in lines), Decimal("0.00"))

    def paragraph(value, style=body):
        return Paragraph(escape(str(value)), style)

    story = []
    for index, title in enumerate(("ORYGINAŁ", "KOPIA")):
        if index:
            story.append(PageBreak())
        story.extend(
            [
                paragraph(f"Załącznik do KP, {title}", heading),
                paragraph(f"Wpis serwisowy ID {job.id} | {issue_date} | {client.name or ''}"),
                paragraph("Specyfikacja pozycji. Nie stanowi odrębnego dowodu wpłaty."),
                Spacer(1, 5 * mm),
            ]
        )
        data = [[paragraph("Pozycja"), paragraph("Kwota (PLN)")]]
        data.extend(
            [
                paragraph(line.name),
                paragraph(f"{_kp_decimal(line.price):.2f}".replace(".", ",")),
            ]
            for line in lines
        )
        data.append(
            [paragraph("Razem (zgodnie z KP)"), paragraph(f"{total:.2f}".replace(".", ","))]
        )
        table = LongTable(data, colWidths=[140 * mm, 37 * mm], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(table)
    document.build(story)
    buf.seek(0)
    return buf

@zestawy_bp.route("/zestawy/<int:set_id>/drukuj_kp.pdf")
@login_required
def drukuj_kp_zestaw(set_id: int):
    """PDF: komplet dokumentów KP dla wszystkich jobów w zestawie (1 strona / job)."""
    from myapp.models import db, ServiceSet, ServiceJob, Client  # dostosuj import

    _register_pl_fonts()
    s = db.get_or_404(ServiceSet, set_id)

    # bierzemy tylko te joby, które są w „druk_kp” (umówione) i w kolejności sortowania
    rows = (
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

    from .issuer import use_sample_receipt, sample_template

    if use_sample_receipt():
        template_path = sample_template()
    else:
        template_path = _kp_template_path()
    writer = PdfWriter()
    today = date.today().strftime("%Y-%m-%d")

    for job, client in rows:
        # tylko linie z KP modal (service_lines), filtrujemy cenę > 0
        lines = [
            sl for sl in (job.service_lines or []) if sl.price and Decimal(str(sl.price)) != 0
        ]

        # The fixed template has six rows; never discard paid positions.
        visible_lines = lines
        if len(lines) > 6:
            remainder = sum((_kp_decimal(line.price) for line in lines[5:]), Decimal("0.00"))
            visible_lines = list(lines[:5]) + [
                SimpleNamespace(
                    name=f"Pozostałe pozycje, załącznik (ID {job.id})", price=remainder
                )
            ]
        overlay_buf = _draw_kp_page(job, client, visible_lines, today)
        overlay_pdf = PdfReader(overlay_buf)

        # 2) Strona z templatki
        base_pdf = PdfReader(template_path)
        page = writer.add_page(base_pdf.pages[0])
        page.merge_page(overlay_pdf.pages[0])
        if len(lines) > 6:
            appendix = PdfReader(_kp_overflow_appendix(job, client, lines, today))
            for appendix_page in appendix.pages:
                writer.add_page(appendix_page)

    out = BytesIO()
    writer.write(out)
    out.seek(0)
    fname = f"KP_{(s.execution_date or today)}_{s.name}.pdf".replace(" ", "_")
    return send_file(out, mimetype="application/pdf", as_attachment=True, download_name=fname)
