import os
from pathlib import Path

from flask import Flask
from dotenv import load_dotenv
from myapp.config import Config

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

from myapp.extensions import db, migrate, login_manager

@login_manager.user_loader
def load_user(user_id):
    from myapp.models import User

    return db.session.get(User, int(user_id))

def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)
    Config.load(app)
    app.jinja_env.add_extension("jinja2.ext.loopcontrols")

    app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "uploads")
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    app.config["CLIENT_PHOTO_ROOT"] = os.getenv(
        "CLIENT_PHOTO_ROOT", os.path.join(app.instance_path, "client-photos")
    )

    @app.before_request
    def protect_legacy_photo_paths():
        from flask import request, abort

        if request.path.startswith("/static/uploads/"):
            abort(404)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)

    from myapp import tenancy
    from myapp.views.marketing import marketing_bp, install_public_guards

    app.register_blueprint(marketing_bp)
    from myapp.demo import check_demo_expiration
    from myapp.demo_cleanup import clean_demos

    app.before_request(check_demo_expiration)
    app.cli.command("clean-demos")(clean_demos)
    install_public_guards(app)

    from myapp.views.auth_routes import auth_bp
    from myapp.views.dashboard import dashboard_bp
    from myapp.views.client_routes import client_bp
    from myapp.views.zestawy_routes import zestawy_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(client_bp)
    app.register_blueprint(zestawy_bp)
    from myapp.views.location_routes import location_bp

    app.register_blueprint(location_bp)

    with app.app_context():
        import myapp.models  # noqa: F401

    from myapp.views.mobile_app import mobile_app_bp

    app.register_blueprint(mobile_app_bp)

    return app
