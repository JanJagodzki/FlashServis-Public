from flask import url_for
from myapp.models import ServiceJob
from myapp.views.zestawy_routes.kp_lines import _kp_decimal
from myapp.views.zestawy_routes.money_words import _slownie_kwota
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr as qrbarcode
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics

def _draw_qr(c, *, url: str, x: float, y_top: float, size_mm: float):
    """
    Rysuje kod QR o boku size_mm (mm) tak, że (x, y_top) to lewy GÓRNY narożnik.
    """
    try:
        code = qrbarcode.QrCodeWidget(url)
        x0, y0, x1, y1 = code.getBounds()
        w, h = (x1 - x0), (y1 - y0)
        size = size_mm * mm
        d = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
        d.add(code)
        # reportlab ma układ od dołu, więc przesuwamy o -size po Y
        renderPDF.draw(d, c, x, y_top - size)
    except Exception:
        # awaryjnie zaznacz ramkę z podpisem
        c.rect(x, y_top - size_mm * mm, size_mm * mm, size_mm * mm, stroke=1, fill=0)
        c.setFont("DejaVu", 6)
        c.drawCentredString(x + (size_mm * mm) / 2, y_top - (size_mm * mm) / 2, "QR err")

def money_text(value):
    return f"{_kp_decimal(value):.2f}".replace(".", ",")

def previous_service_date(job):
    if not getattr(job, "equipment_id", None) or not job.scheduled_date:
        return None

    previous = (
        ServiceJob.query.filter(
            ServiceJob.equipment_id == job.equipment_id,
            ServiceJob.id != job.id,
            ServiceJob.scheduled_date.isnot(None),
            ServiceJob.scheduled_date < job.scheduled_date,
        )
        .order_by(
            ServiceJob.scheduled_date.desc(),
            ServiceJob.id.desc(),
        )
        .first()
    )
    if previous:
        return previous.scheduled_date
    return None

def draw_half(
    c,
    *,
    x,
    y_top,
    w,
    h,
    title,
    job,
    client,
    lines,
    payable_total,
    issue_date,
    kp_regular_font,
    kp_bold_font,
):
    font_regular = kp_regular_font
    font_bold = kp_bold_font

    def draw_fit(
        text,
        x0,
        y0,
        max_width,
        size=11.0,
        bold=False,
        align="left",
    ):
        """
        Rysuje tekst ZAWSZE w zadanym rozmiarze czcionki.

        Jeżeli tekst jest za długi, nie zmniejszamy fontu (żeby KP było
        czytelne), tylko delikatnie ściskamy tekst poziomo do dostępnej
        szerokości. Dzięki temu wszystkie fonty mogą być >= 4 pkt większe
        niż w poprzednim układzie bez wychodzenia poza ramki.
        """
        text = str(text or "")
        if bold:
            face = font_bold
        else:
            face = font_regular
        c.setFont(face, size)

        natural_width = pdfmetrics.stringWidth(text, face, size)
        if natural_width <= max_width or natural_width <= 0:
            if align == "right":
                c.drawRightString(x0, y0, text)
            elif align == "center":
                c.drawCentredString(x0, y0, text)
            else:
                c.drawString(x0, y0, text)
            return

        scale_x = max_width / natural_width
        scaled_width = natural_width * scale_x

        if align == "right":
            draw_x = x0 - scaled_width
        elif align == "center":
            draw_x = x0 - scaled_width / 2.0
        else:
            draw_x = x0

        c.saveState()
        c.translate(draw_x, y0)
        c.scale(scale_x, 1.0)
        c.setFont(face, size)
        c.drawString(0, 0, text)
        c.restoreState()

    left = x + 2.0 * mm
    right = x + w - 2.0 * mm
    price_split = x + w * 0.70
    header_split = x + w * 0.52
    bottom = y_top - h

    # Rama KP.
    c.setLineWidth(0.55)
    c.setStrokeColor(colors.black)
    c.rect(x, bottom, w, h, stroke=1, fill=0)

    # 1. Tytuł
    title_h = 7 * mm
    y_title_bottom = y_top - title_h
    c.setFillColor(colors.HexColor("#f3f3f3"))
    c.rect(x, y_title_bottom, w, title_h, stroke=1, fill=1)
    c.setFillColor(colors.black)

    draw_fit(
        f"Dowód wpłaty KP - {title}",
        x + w / 2,
        y_top - 5.0 * mm,
        w - 5 * mm,
        size=12.2,
        bold=True,
        align="center",
    )

    # 2. Firma / data / QR
    header_h = 19 * mm
    y_header_bottom = y_title_bottom - header_h
    c.line(x, y_header_bottom, x + w, y_header_bottom)
    c.line(header_split, y_title_bottom, header_split, y_header_bottom)

    from .issuer import receipt_details

    company, bank_title, bank_number = receipt_details()

    yy = y_title_bottom - 3.2 * mm
    for idx, text_value in enumerate(company):
        draw_fit(
            text_value,
            left,
            yy,
            header_split - left - 1 * mm,
            size=9.6 if idx else 9.9,
            bold=(False),
        )
        yy -= 3.25 * mm

    draw_fit(
        "Data wystawienia:",
        header_split + 2 * mm,
        y_title_bottom - 4.2 * mm,
        w * 0.45 - 4 * mm,
        size=9.4,
    )
    draw_fit(
        issue_date,
        right,
        y_title_bottom - 4.2 * mm,
        w * 0.25,
        size=10.4,
        bold=False,
        align="right",
    )

    qr_mm = 14.5
    qr_x = header_split + 2.0 * mm
    qr_top = y_title_bottom - 5.5 * mm
    qr_url = url_for(
        "client.mobile_service_job",
        job_id=job.id,
        _external=True,
    )
    _draw_qr(
        c,
        url=qr_url,
        x=qr_x,
        y_top=qr_top,
        size_mm=qr_mm,
    )

    service_date = job.scheduled_date.strftime("%d.%m.%Y") if job.scheduled_date else "-"
    prev_date = previous_service_date(job)
    if prev_date:
        prev_text = prev_date.strftime("%d.%m.%Y")
    else:
        prev_text = "-"

    meta_x = qr_x + qr_mm * mm + 2.2 * mm
    meta_w = right - meta_x

    draw_fit(
        f"Serwis: {service_date}",
        meta_x,
        y_title_bottom - 9.0 * mm,
        meta_w,
        size=9.2,
        bold=False,
    )
    draw_fit(
        f"Poprzedni: {prev_text}",
        meta_x,
        y_title_bottom - 12.3 * mm,
        meta_w,
        size=8.9,
    )

    kp_order = getattr(job, "kp_order", None)
    if kp_order not in (None, ""):
        order_text = str(kp_order)
    else:
        order_text = "-"

    draw_fit(
        f"LP: {order_text}   ID: {job.id}",
        meta_x,
        y_title_bottom - 15.5 * mm,
        meta_w,
        size=8.9,
        bold=False,
    )

    # 3. Wpłacający
    payer_label_h = 4.2 * mm
    y_payer_label_bottom = y_header_bottom - payer_label_h
    c.line(x, y_payer_label_bottom, x + w, y_payer_label_bottom)

    draw_fit(
        "WPŁACAJĄCY",
        left,
        y_header_bottom - 3.2 * mm,
        w - 4 * mm,
        size=9.2,
        bold=False,
    )

    payer_h = 11.0 * mm
    y_payer_bottom = y_payer_label_bottom - payer_h
    c.line(x, y_payer_bottom, x + w, y_payer_bottom)

    payer_split = x + w * 0.70
    c.line(
        payer_split,
        y_payer_label_bottom,
        payer_split,
        y_payer_bottom,
    )

    draw_fit(
        (client.name or "").upper(),
        left,
        y_payer_label_bottom - 4.2 * mm,
        payer_split - left - 1 * mm,
        size=10.3,
        bold=False,
    )

    address = " ".join(
        part
        for part in [
            client.postal_code or "",
            client.city or "",
            client.address or "",
        ]
        if part
    )
    draw_fit(
        address.upper(),
        left,
        y_payer_label_bottom - 8.4 * mm,
        payer_split - left - 1 * mm,
        size=9.5,
    )

    phones = [str(getattr(client, key, "") or "").strip() for key in ("phone", "phone2")]
    phones = [phone for phone in phones if phone]

    # NUMER TELEFONU, wyraźnie większy i pogrubiony.
    draw_fit(
        ", ".join(phones) or "-",
        right,
        y_payer_label_bottom - 4.2 * mm,
        right - payer_split - 1.5 * mm,
        size=9.5,
        bold=False,
        align="right",
    )

    if job.start_time:
        h1 = job.start_time.strftime("%H:%M")
    else:
        h1 = "--:--"
    if job.end_time:
        h2 = job.end_time.strftime("%H:%M")
    else:
        h2 = "--:--"

    draw_fit(
        f"od {h1} do {h2}",
        right,
        y_payer_label_bottom - 8.4 * mm,
        right - payer_split - 1.5 * mm,
        size=9.2,
        bold=False,
        align="right",
    )

    # 4. Nagłówek tabeli
    table_header_h = 5.2 * mm
    y_table_header_bottom = y_payer_bottom - table_header_h

    c.setFillColor(colors.HexColor("#d6d6d6"))
    c.rect(
        x,
        y_table_header_bottom,
        w,
        table_header_h,
        stroke=1,
        fill=1,
    )
    c.setFillColor(colors.black)
    c.line(
        price_split,
        y_payer_bottom,
        price_split,
        y_table_header_bottom,
    )

    draw_fit(
        "ZA CO",
        left,
        y_payer_bottom - 3.8 * mm,
        price_split - left - 1 * mm,
        size=9.6,
        bold=False,
    )
    draw_fit(
        "WINIEN/MA KASA",
        price_split + (x + w - price_split) / 2,
        y_payer_bottom - 3.8 * mm,
        x + w - price_split - 2 * mm,
        size=9.4,
        bold=False,
        align="center",
    )

    # 5. Pozycje, każda zapisana ServiceLine trafia do dokumentu.
    raw_lines = list(lines or [])
    rows_count = max(4, len(raw_lines) or 1)

    rows_block_h = 19.6 * mm
    row_h_local = rows_block_h / rows_count
    y_rows_bottom = y_table_header_bottom - rows_block_h

    c.line(
        price_split,
        y_table_header_bottom,
        price_split,
        y_rows_bottom,
    )

    # Dokładnie +4 pkt względem starego algorytmu.
    old_line_font = max(3.2, 5.7 - max(0, rows_count - 4) * 0.35)
    line_font = old_line_font + 4.0

    for index in range(rows_count):
        row_top = y_table_header_bottom - index * row_h_local
        row_bottom = row_top - row_h_local
        c.line(x, row_bottom, x + w, row_bottom)

        if index < len(raw_lines):
            line = raw_lines[index]
            baseline = row_bottom + max(0.85 * mm, row_h_local * 0.24)

            # CAŁA SEKCJA "ZA CO" WIELKIMI LITERAMI.
            draw_fit(
                str(
                    "Serwis całkowity"
                    if (line.name or "").strip().casefold()
                    in ("serwis (brak przypisanego schematu)", "brak przypisanego schematu")
                    else (line.name or "")
                ).upper(),
                left,
                baseline,
                price_split - left - 1.2 * mm,
                size=line_font,
                bold=False,
            )

            # KAŻDA CENA POGRUBIONA.
            draw_fit(
                money_text(line.price),
                right,
                baseline,
                right - price_split - 1.5 * mm,
                size=line_font,
                bold=False,
                align="right",
            )

    # 6. Razem
    total_h = 5.4 * mm
    y_total_bottom = y_rows_bottom - total_h
    c.line(x, y_total_bottom, x + w, y_total_bottom)
    c.line(
        price_split,
        y_rows_bottom,
        price_split,
        y_total_bottom,
    )

    draw_fit(
        "RAZEM",
        price_split - 1.5 * mm,
        y_rows_bottom - 3.8 * mm,
        price_split - left,
        size=9.8,
        bold=False,
        align="right",
    )
    draw_fit(
        money_text(payable_total),
        right,
        y_rows_bottom - 3.8 * mm,
        right - price_split - 1.5 * mm,
        size=10.3,
        bold=False,
        align="right",
    )

    # 7. Słownie
    words_h = 5.0 * mm
    y_words_bottom = y_total_bottom - words_h
    c.line(x, y_words_bottom, x + w, y_words_bottom)

    try:
        words = _slownie_kwota(_kp_decimal(payable_total))
    except Exception:
        words = money_text(payable_total)

    draw_fit(
        f"SŁOWNIE: {words}".upper(),
        left,
        y_total_bottom - 3.55 * mm,
        w - 4 * mm,
        size=9.1,
        bold=False,
    )

    # 8. Przelew / konto
    # Większy blok niż wcześniej (14.5 mm zamiast 10.8 mm), a pole
    # "PŁATNE DO" dostaje osobny, wysoki wiersz z długą linią do wpisania daty.
    bank_h = 14.5 * mm
    y_bank_bottom = y_words_bottom - bank_h
    c.line(x, y_bank_bottom, x + w, y_bank_bottom)

    draw_fit(
        bank_title,
        left,
        y_words_bottom - 3.2 * mm,
        w - 4 * mm,
        size=9.0,
        bold=False,
    )
    draw_fit(
        bank_number,
        left,
        y_words_bottom - 6.5 * mm,
        w - 4 * mm,
        size=8.65,
        bold=False,
    )

    # Oddzielony wiersz na termin płatności.
    pay_row_top = y_words_bottom - 8.2 * mm
    c.line(x, pay_row_top, x + w, pay_row_top)

    pay_y = y_words_bottom - 12.2 * mm
    pay_label = "PŁATNE DO:"
    pay_label_size = 8.7
    c.setFont(font_regular, pay_label_size)
    c.drawString(left, pay_y, pay_label)

    label_w = pdfmetrics.stringWidth(pay_label, font_regular, pay_label_size)
    date_line_x1 = left + label_w + 3.0 * mm
    date_line_x2 = right - 8.0 * mm

    # Długi pusty odcinek do ręcznego wpisania daty.
    c.setLineWidth(0.8)
    c.line(date_line_x1, pay_y - 0.7 * mm, date_line_x2, pay_y - 0.7 * mm)
    draw_fit(
        "r.",
        right,
        pay_y,
        7 * mm,
        size=8.7,
        bold=False,
        align="right",
    )
    c.setLineWidth(0.55)

    # 9. Stopka podpisów
    footer_top = y_bank_bottom
    footer_bottom = bottom + 1.2 * mm
    if footer_bottom >= footer_top:
        footer_bottom = bottom

    mid_x = x + w / 2
    c.line(mid_x, footer_top, mid_x, footer_bottom)

    draw_fit(
        "WYSTAWIŁ",
        x + w * 0.25,
        footer_top - 3.2 * mm,
        w * 0.45,
        size=8.6,
        bold=False,
        align="center",
    )
    draw_fit(
        "KWOTĘ POWYŻSZĄ OTRZYMAŁEM",
        x + w * 0.75,
        footer_top - 3.2 * mm,
        w * 0.45,
        size=8.3,
        bold=False,
        align="center",
    )
