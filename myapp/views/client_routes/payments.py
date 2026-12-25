from datetime import datetime
from flask import jsonify, render_template, request
from flask_login import login_required
from myapp import db
from myapp.models import ServiceJob
from myapp.views.client_routes.blueprint import client_bp
from sqlalchemy import text

def _register_payment_for_completed_job(job_id: int) -> None:
    """
    Dodaje wpis płatności tylko w chwili przejścia serwisu z otwartego na
    zakończony. INSERT nie wykonuje żadnego backfillu starszych serwisów.
    """
    db.session.execute(
        text(
            """
            INSERT INTO service_payments (service_job_id)
            VALUES (:job_id)
            ON CONFLICT (service_job_id) DO NOTHING
            """
        ),
        {"job_id": int(job_id)},
    )

def _payment_amount(job: ServiceJob) -> float:
    """Kwota z job.cost, a awaryjnie suma zapisanych pozycji KP."""
    if job.cost is not None:
        return float(job.cost or 0)
    return float(sum(float(line.price or 0) for line in (job.service_lines or [])))

@client_bp.route("/payments")
@login_required
def payments():
    from types import SimpleNamespace
    from sqlalchemy import text

    database_rows = (
        db.session.execute(
            text("""
                SELECT
                    sp.id AS payment_id,
                    sp.service_job_id,
                    sp.completed_at,
                    sp.transfer,
                    sp.due_date,
                    sp.settled,

                    sj.scheduled_date,
                    sj.cost,
                    sj.set_id,

                    c.id AS client_id,
                    c.name AS client_name,
                    c.postal_code,
                    c.city,
                    c.address

                FROM service_payments sp
                JOIN service_job sj
                    ON sj.id = sp.service_job_id
                JOIN client c
                    ON c.id = sj.client_id

                ORDER BY sp.completed_at DESC, sp.id DESC
            """)
        )
        .mappings()
        .all()
    )

    rows = []

    for item in database_rows:
        job = SimpleNamespace(
            id=int(item["service_job_id"]),
            scheduled_date=item["scheduled_date"],
            set_id=item["set_id"],
        )

        client = SimpleNamespace(
            id=int(item["client_id"]),
            name=item["client_name"],
            postal_code=item["postal_code"],
            city=item["city"],
            address=item["address"],
        )

        rows.append(
            {
                "payment_id": int(item["payment_id"]),
                "job": job,
                "client": client,
                "completed_at": item["completed_at"],
                "transfer": bool(item["transfer"]),
                "due_date": item["due_date"],
                "settled": bool(item["settled"]),
                "amount": float(item["cost"] or 0),
            }
        )

    unsettled_total = sum(row["amount"] for row in rows if not row["settled"])

    return render_template(
        "payments.html",
        rows=rows,
        unsettled_total=unsettled_total,
    )

@client_bp.route("/payments/<int:job_id>/update", methods=["POST"])
@login_required
def update_payment(job_id: int):
    """Zapisuje przelew, termin płatności i status rozliczenia."""
    # Wpis płatności pozostaje dostępny także po dezaktywacji klienta.
    job = db.get_or_404(ServiceJob, job_id)
    if not job.completed:
        return jsonify({"ok": False, "error": "Serwis nie jest zakończony."}), 409

    data = request.get_json(silent=True) or {}
    due_date_raw = str(data.get("due_date") or "").strip()
    due_date = None
    if due_date_raw:
        try:
            due_date = datetime.strptime(due_date_raw, "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"ok": False, "error": "Nieprawidłowa data."}), 400

    result = db.session.execute(
        text(
            """
            UPDATE service_payments
            SET transfer = :transfer,
                due_date = :due_date,
                settled = :settled
            WHERE service_job_id = :job_id
            """
        ),
        {
            "job_id": int(job.id),
            "transfer": bool(data.get("transfer")),
            "due_date": due_date,
            "settled": bool(data.get("settled")),
        },
    )
    if result.rowcount == 0:
        return jsonify({"ok": False, "error": "Brak wpisu płatności."}), 404

    db.session.commit()
    return jsonify({"ok": True})

@client_bp.route("/payments/<int:job_id>/settled", methods=["GET", "POST"])
@login_required
def payment_settled(job_id: int):
    from sqlalchemy import text

    job = db.get_or_404(ServiceJob, job_id)

    # Pobranie aktualnego statusu
    if request.method == "GET":
        settled = db.session.execute(
            text("""
                SELECT settled
                FROM service_payments
                WHERE service_job_id = :job_id
            """),
            {"job_id": int(job.id)},
        ).scalar()

        return jsonify(
            {
                "ok": True,
                "completed": bool(job.completed),
                "payment_exists": settled is not None,
                "settled": bool(settled),
            }
        )

    # Nie pozwalamy rozliczyć niezakończonego serwisu
    if not job.completed:
        return jsonify({"ok": False, "error": "Najpierw zapisz serwis jako zakończony."}), 409

    data = request.get_json(silent=True) or {}
    settled = bool(data.get("settled"))

    # Jeżeli wpis płatności jeszcze nie istnieje, utworzy go
    # istniejący już w Twoim client_routes helper.
    _register_payment_for_completed_job(job.id)

    db.session.execute(
        text("""
            UPDATE service_payments
            SET settled = :settled
            WHERE service_job_id = :job_id
        """),
        {
            "job_id": int(job.id),
            "settled": settled,
        },
    )

    db.session.commit()

    return jsonify(
        {
            "ok": True,
            "completed": True,
            "settled": settled,
        }
    )
