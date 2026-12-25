import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import urlsplit
from flask import (
    Blueprint,
    current_app,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
)
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from myapp.models import db, User
from myapp.tenancy import SaaSAccount, new_schema_name, provision_tenant
from myapp.views.marketing import PLANS

auth_bp = Blueprint("auth", __name__)

def csrf_token():
    return session.setdefault("_login_token", secrets.token_urlsafe(32))

def valid_csrf():
    return hmac.compare_digest(str(request.form.get("login_token", "")), csrf_token())

def limited(action, maximum):
    # Shared by workers and restarts; Nginx overwrites X-Real-IP on this host.
    if request.remote_addr in ("127.0.0.1", "::1"):
        ip = request.headers.get("X-Real-IP", request.remote_addr)
    else:
        ip = request.remote_addr
    key = hashlib.sha256((action + ":" + str(ip)).encode()).hexdigest()
    window = int(time.time()) // 900
    count = db.session.execute(
        text("""INSERT INTO public.saas_auth_attempts (key, count, "window")
        VALUES (:key, 1, :window) ON CONFLICT (key) DO UPDATE SET
        count=CASE WHEN saas_auth_attempts."window"=:window THEN saas_auth_attempts.count+1 ELSE 1 END,
        "window"=:window RETURNING count"""),
        {"key": key, "window": window},
    ).scalar_one()
    db.session.commit()
    return count > maximum

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    status = 200
    if request.method == "POST":
        if not valid_csrf():
            flash("Formularz wygasł. Spróbuj ponownie.", "danger")
            status = 400
        elif limited("login", 30):
            flash("Zbyt wiele prób. Spróbuj ponownie za 15 minut.", "danger")
            status = 429
        else:
            username = request.form.get("username", "").strip()[:150]
            password = request.form.get("password", "")
            user = User.query.filter_by(username=username).first()
            if (
                user
                and len(password) <= 256
                and user.check_password(password)
                and db.session.get(SaaSAccount, user.id)
            ):
                session.clear()
                login_user(user)
                target = request.args.get("next", "")
                parsed = urlsplit(target)
                if (
                    target.startswith("/")
                    and not target.startswith("//")
                    and not parsed.netloc
                    and not parsed.scheme
                    and "\\" not in target
                    and not any(ord(c) < 32 for c in target)
                ):
                    return redirect(target)
                return redirect(url_for("dashboard.dashboard"))
            flash("Nieprawidłowy login lub hasło.", "danger")
            status = 401
    return render_template("saas_auth.html", mode="login", login_token=csrf_token()), status

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    plan = request.form.get("plan", request.args.get("plan", "basic"))
    if plan in PLANS:
        plan = plan
    else:
        plan = "basic"
    status = 200
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        company = request.form.get("company", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = None
        if not valid_csrf():
            error = "Formularz wygasł. Spróbuj ponownie."
        elif limited("register", 8):
            error = "Zbyt wiele prób rejestracji. Spróbuj ponownie za 15 minut."
            status = 429
        elif not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}", username):
            error = "Login: 3 do 80 znaków, litery bez polskich znaków, cyfry, kropka, myślnik lub podkreślenie."
        elif not 2 <= len(company) <= 180:
            error = "Podaj nazwę firmy lub swoje imię (2 do 180 znaków)."
        elif len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            error = "Podaj poprawny adres e-mail."
        elif not 12 <= len(password) <= 128:
            error = "Nowe hasło musi mieć od 12 do 128 znaków."
        elif password != request.form.get("confirm", ""):
            error = "Hasła muszą być takie same."
        elif User.query.filter_by(username=username).first():
            error = "Ten login jest zajęty. Wybierz inny."
        if error:
            flash(error, "danger")
            if status == 429:
                status = status
            else:
                status = 400
        else:
            try:
                user = User(username=username)
                user.set_password(password)
                db.session.add(user)
                db.session.flush()
                schema = new_schema_name()
                provision_tenant(db.session.connection(), schema)
                db.session.add(
                    SaaSAccount(
                        user_id=user.id,
                        schema_name=schema,
                        company=company,
                        email=email,
                        plan="basic",
                        requested_plan=plan,
                    )
                )
                db.session.commit()
                session.clear()
                flash(
                    "Konto utworzone. Zaloguj się, aby rozpocząć w swojej pustej przestrzeni.",
                    "success",
                )
                return redirect(url_for("auth.login"))
            except IntegrityError:
                db.session.rollback()
                flash("Ten login jest już zajęty. Wybierz inny.", "danger")
                status = 409
            except Exception:
                db.session.rollback()
                current_app.logger.exception("Tenant registration failed")
                flash("Nie udało się utworzyć konta. Spróbuj ponownie później.", "danger")
                status = 503
    return render_template(
        "saas_auth.html", mode="register", login_token=csrf_token(), selected_plan=plan
    ), status

@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("marketing.landing"))
