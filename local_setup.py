"""Przygotowanie świeżej, lokalnej instalacji demonstracyjnej."""

import argparse
import os
from pathlib import Path
import secrets

from dotenv import dotenv_values
from openpyxl import Workbook
from sqlalchemy import text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent


def prepare():
    password = secrets.token_hex(24)
    example = Path(".env.example").read_text(encoding="utf-8")
    config = example.replace("LOCAL_DB_PASSWORD", password)
    config = config.replace("LOCAL_SESSION_SECRET", secrets.token_hex(32))
    with Path(".env").open("x", encoding="utf-8") as file:
        file.write(config)
    Path(".env").chmod(0o600)
    Path("data").mkdir(exist_ok=True)
    book = Workbook()
    sheet = book.active
    sheet.append(["Kod", "Województwo", "Powiat", "Gmina", "Miejscowość"])
    for code, city in [("60-100", "Poznań"), ("60-101", "Poznań"), ("61-001", "Poznań")]:
        sheet.append([code, "Wielkopolskie", city, city, city])
    with Path("data/example.xlsx").open("xb") as file:
        book.save(file)
    print("Gotowe. Uruchom docker compose up -d --wait")


def init_db():
    config = dotenv_values(".env")
    url = make_url(config["DATABASE_URI"])
    if (
        (url.host, url.port, url.database, url.username)
        != ("127.0.0.1", 5433, "flashservis_dev", "flashservis_dev")
        or url.query
        or url.drivername != "postgresql+psycopg2"
    ):
        raise RuntimeError("Wymagana lokalna baza z compose.yaml")
    os.environ["DATABASE_URI"] = config["DATABASE_URI"]
    from myapp import create_app, db
    from myapp.service_rules import install_visit_rule
    from myapp.views.zestawy_routes.fonts import _register_pl_fonts
    from myapp.views.zestawy_routes.issuer import sample_template

    with create_app().app_context():
        with db.engine.begin() as conn:
            if conn.execute(
                text("SELECT 1 FROM pg_tables WHERE schemaname = 'public' LIMIT 1")
            ).first():
                raise RuntimeError("Baza musi być pusta")
            tables = [t for t in db.metadata.sorted_tables if t.schema == "public"]
            db.metadata.create_all(bind=conn, tables=tables)
            install_visit_rule(conn, [])
            _register_pl_fonts()
            with Path("myapp/templatka na KP.pdf").open("xb") as file:
                file.write(sample_template().read())
    print("Baza jest gotowa. Uruchom python -m flask --app wsgi:app run")


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["prepare", "init-db"])
    if parser.parse_args().step == "prepare":
        prepare()
    else:
        init_db()
