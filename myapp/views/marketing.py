import os
from flask import Blueprint, Response, render_template, request, redirect, url_for
from flask_login import current_user

marketing_bp = Blueprint("marketing", __name__)
PLANS = {"basic": "Podstawowy", "standard": "Standardowy", "premium": "Premium"}

@marketing_bp.route("/")
def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    from myapp.views.auth_routes import csrf_token

    return render_template("marketing.html", plans=PLANS, login_token=csrf_token())

@marketing_bp.post("/demo")
def demo():
    from myapp.demo import create_demo

    return create_demo()

@marketing_bp.route("/robots.txt")
def robots():
    return Response(
        "User-agent: *\nAllow: /$\nAllow: /static/\nDisallow: /\nSitemap: "
        + public_origin()
        + "/sitemap.xml\n",
        mimetype="text/plain",
    )

@marketing_bp.route("/sitemap.xml")
def sitemap():
    from xml.sax.saxutils import escape

    return Response(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'
        + escape(public_origin())
        + "/</loc></url></urlset>",
        mimetype="application/xml",
    )

def public_origin():
    # Fixed deployment configuration: never reflect an untrusted Host header.
    return os.environ.get("FLASHSERVIS_PUBLIC_ORIGIN", "http://127.0.0.1:5000").rstrip("/")

def install_public_guards(app):
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=True,
        MAX_CONTENT_LENGTH=25 * 1024 * 1024,
    )

    @app.context_processor
    def marketing_context():
        return {"public_origin": public_origin(), "plan_names": PLANS}

    @app.before_request
    def require_tenant():
        endpoint = request.endpoint or ""
        if endpoint in ("mobile_app.auth_session", "mobile_app.login_api"):
            return
        if endpoint.startswith("marketing.") or endpoint in (
            "static",
            "auth.login",
            "auth.register",
            "auth.logout",
        ):
            return
        if not current_user.is_authenticated:
            if request.path.startswith(("/api/", "/mobile/api/")):
                return {"error": "Wymagane logowanie"}, 401
            return redirect(url_for("auth.login", next=request.full_path))
        from myapp.tenancy import tenant_schema

        tenant_schema()  # Fail closed for an authenticated but unassigned account.

    @app.after_request
    def private_headers(response):
        if request.endpoint == "marketing.landing":
            response.headers["Cache-Control"] = "private, no-store"
            if current_user.is_authenticated:
                response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if request.endpoint not in (
            "marketing.landing",
            "marketing.robots",
            "marketing.sitemap",
            "static",
        ):
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            response.headers["Cache-Control"] = "private, no-store"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return response
