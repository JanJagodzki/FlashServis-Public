"""Odizolowane, czasowe konta testowe w istniejącym systemie firm."""

import secrets
from datetime import datetime, timedelta, timezone

from flask import abort, flash, redirect, request, session, url_for, current_app
from flask_login import current_user, login_user
from sqlalchemy import text

from myapp import db
from myapp.demo_data import add_examples
from myapp.models import Client, User
from myapp.tenancy import SaaSAccount, new_schema_name, provision_tenant

CLIENT_LIMIT = 10
DURATION = timedelta(hours=2)
MAX_ACTIVE = 50

def demo_full():
    if not session.get("demo_until"):
        return False
    # Drugie zgłoszenie w tym samym czasie czeka na zapis pierwszego.
    db.session.execute(
        text("SELECT pg_advisory_xact_lock(5021, :uid)"), {"uid": current_user.id}
    )
    return Client.query.count() >= CLIENT_LIMIT

def check_demo_expiration():
    deadline = session.get("demo_until")
    if deadline and datetime.now(timezone.utc).timestamp() >= deadline:
        session.clear()
        if request.path.startswith(("/api/", "/mobile/api/")):
            abort(401)
        flash("Sesja demo zakończyła się. Możesz otworzyć nowe demo.", "info")
        return redirect(url_for("auth.login"))

def create_demo():
    from myapp.views.auth_routes import limited, valid_csrf

    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    if not valid_csrf():
        abort(400, description="Formularz wygasł. Odśwież stronę.")
    if limited("demo", 8):
        abort(429, description="Zbyt wiele sesji demo. Spróbuj ponownie za 15 minut.")

    try:
        # Osobny identyfikator, schemat i katalog zdjęć dla każdej sesji.
        db.session.execute(text("SELECT pg_advisory_xact_lock(5021, 0)"))
        if SaaSAccount.query.filter_by(plan="demo").count() >= MAX_ACTIVE:
            db.session.rollback()
            flash("Wszystkie miejsca w demo są zajęte. Spróbuj później.", "info")
            return redirect(url_for("auth.login"))

        schema = new_schema_name()
        username = "demo_" + schema.removeprefix("tenant_")
        user = User(username=username)
        user.set_password(secrets.token_urlsafe(48))
        db.session.add(user)
        db.session.flush()
        provision_tenant(db.session.connection(), schema)
        account = SaaSAccount(
            user_id=user.id,
            schema_name=schema,
            company="Demo",
            email=username + "@example.invalid",
            plan="demo",
            requested_plan="demo",
        )
        db.session.add(account)
        db.session.flush()
        db.session.execute(
            text("SELECT set_config('search_path', :schema, true)"), {"schema": schema}
        )
        add_examples()
        db.session.flush()
        expires = (account.created_at + DURATION).timestamp()
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Nie udało się przygotować demo")
        flash("Demo jest chwilowo niedostępne. Spróbuj ponownie później.", "danger")
        return redirect(url_for("auth.login"))

    session.clear()
    login_user(user)
    session["demo_until"] = expires
    return redirect(url_for("client.real_clients"))
