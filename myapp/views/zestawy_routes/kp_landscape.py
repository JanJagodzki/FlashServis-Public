from flask_login import login_required
from myapp.models import Client, ServiceJob, ServiceSet, db
from myapp.views.zestawy_routes.blueprint import zestawy_bp
from myapp.views.zestawy_routes.fonts import _kp_document_fonts
from myapp.views.zestawy_routes.kp_drawing import draw_half
from myapp.views.zestawy_routes.kp_lines import _kp_document_for_current_job

@zestawy_bp.route("/zestawy/<int:set_id>/druk_kp_2up_landscape.pdf")
@login_required
def druk_kp_2up_landscape(set_id: int):
    # FLASH_SERVIS_KP_FINAL_20261009: niezależne fonty regular / bold.
    """
    Dokument KP 2×2:
      ORYGINAŁ klient 1 | ORYGINAŁ klient 2
      KOPIA    klient 1 | KOPIA    klient 2

    Zachowuje QR, LP po sortowaniu, ID, datę bieżącego i poprzedniego serwisu.
    Pozycje/ceny po ręcznym zapisie podglądu pochodzą z ServiceLine 1:1.
    """
    from io import BytesIO
    from datetime import date

    from flask import request, send_file
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm

    kp_regular_font, kp_bold_font = _kp_document_fonts()
    service_set = db.get_or_404(ServiceSet, set_id)

    query = (
        db.session.query(ServiceJob, Client)
        .join(Client, Client.id == ServiceJob.client_id)
        .filter(ServiceJob.set_id == set_id)
    )

    # Płatności -> druk jednego konkretnego dokumentu.
    single_job_id = request.args.get("job_id", type=int)
    if single_job_id is not None:
        query = query.filter(ServiceJob.id == single_job_id)

    # Druk zaznaczonych z tabeli zestawu.
    selected_only = request.args.get("selected_only") == "1"
    selected_job_ids = set()

    for raw_value in request.args.getlist("job_ids"):
        for value in str(raw_value).split(","):
            value = value.strip()
            if value.isdigit():
                selected_job_ids.add(int(value))

    if selected_only:
        if not selected_job_ids:
            return "Nie wybrano żadnych dokumentów KP.", 400
        query = query.filter(ServiceJob.id.in_(selected_job_ids))

    pairs = query.order_by(
        ServiceJob.kp_order.asc().nullslast(),
        ServiceJob.scheduled_date.asc().nullslast(),
        Client.name.asc(),
    ).all()

    page_w, page_h = landscape(A4)
    # Minimalnie większe pola pojedynczego KP, żeby większe fonty
    # nadal mieściły się wygodnie w układzie 2x2.
    margin_x = 4 * mm
    margin_y = 3 * mm
    row_gap = 2 * mm
    half_gap = 4 * mm
    row_h = (page_h - 2 * margin_y - row_gap) / 2.0
    half_w = (page_w - 2 * margin_x - half_gap) / 2.0
    left_x = margin_x
    right_x = margin_x + half_w + half_gap
    top_row_y = page_h - margin_y

    issue_date_obj = service_set.execution_date or date.today()
    issue_date = issue_date_obj.strftime("%Y-%m-%d")

    out = BytesIO()
    c = canvas.Canvas(out, pagesize=landscape(A4))
    c.setTitle(f"KP_2UP_LANDSCAPE_{issue_date}_{service_set.name}")

    for index in range(0, len(pairs), 2):
        bottom_row_y = top_row_y - row_h - row_gap

        # Klient 1
        job1, client1 = pairs[index]
        lines1, total1 = _kp_document_for_current_job(job1)

        draw_half(
            c,
            x=left_x,
            y_top=top_row_y,
            w=half_w,
            h=row_h,
            title="ORYGINAŁ",
            job=job1,
            client=client1,
            lines=lines1,
            payable_total=total1,
            issue_date=issue_date,
            kp_regular_font=kp_regular_font,
            kp_bold_font=kp_bold_font,
        )
        draw_half(
            c,
            x=left_x,
            y_top=bottom_row_y,
            w=half_w,
            h=row_h,
            title="KOPIA",
            job=job1,
            client=client1,
            lines=lines1,
            payable_total=total1,
            issue_date=issue_date,
            kp_regular_font=kp_regular_font,
            kp_bold_font=kp_bold_font,
        )

        # Klient 2
        if index + 1 < len(pairs):
            job2, client2 = pairs[index + 1]
            lines2, total2 = _kp_document_for_current_job(job2)

            draw_half(
                c,
                x=right_x,
                y_top=top_row_y,
                w=half_w,
                h=row_h,
                title="ORYGINAŁ",
                job=job2,
                client=client2,
                lines=lines2,
                payable_total=total2,
                issue_date=issue_date,
                kp_regular_font=kp_regular_font,
                kp_bold_font=kp_bold_font,
            )
            draw_half(
                c,
                x=right_x,
                y_top=bottom_row_y,
                w=half_w,
                h=row_h,
                title="KOPIA",
                job=job2,
                client=client2,
                lines=lines2,
                payable_total=total2,
                issue_date=issue_date,
                kp_regular_font=kp_regular_font,
                kp_bold_font=kp_bold_font,
            )

        c.showPage()

    c.save()
    out.seek(0)

    filename = f"KP_2UP_LANDSCAPE_{issue_date}_{service_set.name}.pdf".replace(" ", "_")
    return send_file(
        out,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
