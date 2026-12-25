"""Sprzątanie wyłącznie wygasłych kont utworzonych przez create_demo."""

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app
from sqlalchemy import text

from myapp import db
from myapp.demo import DURATION
from myapp.models import User
from myapp.tenancy import SaaSAccount

def clean_demos():
    cutoff = datetime.now(timezone.utc) - DURATION
    # Każde konto sprzątamy w osobnej transakcji.
    with db.engine.connect() as conn:
        ids = (
            conn.execute(
                text("""
            SELECT user_id FROM public.saas_accounts
            WHERE plan='demo' AND requested_plan='demo' AND created_at < :cutoff
        """),
                {"cutoff": cutoff},
            )
            .scalars()
            .all()
        )

    removed = 0
    for uid in ids:
        with db.engine.begin() as conn:
            row = conn.execute(
                text("""
                SELECT a.schema_name, a.email, u.username FROM public.saas_accounts a
                JOIN public.users u ON a.user_id=u.id
                WHERE a.user_id=:uid AND a.plan='demo' AND a.requested_plan='demo'
                  AND a.company='Demo' AND a.created_at < :cutoff FOR UPDATE SKIP LOCKED
            """),
                {"uid": uid, "cutoff": cutoff},
            ).first()
            if not row or not re.fullmatch(r"tenant_[0-9a-f]{32}", row.schema_name):
                continue
            name = "demo_" + row.schema_name[7:]
            if row.username != name or row.email != name + "@example.invalid":
                continue
            conn.execute(text("SET LOCAL lock_timeout='3s'"))
            conn.execute(text(f'DROP SCHEMA "{row.schema_name}" CASCADE'))
            conn.execute(SaaSAccount.__table__.delete().where(SaaSAccount.user_id == uid))
            conn.execute(User.__table__.delete().where(User.id == uid))
        folder = Path(current_app.config["CLIENT_PHOTO_ROOT"]) / "tenants" / row.schema_name
        if folder.is_dir() and not folder.is_symlink() and not folder.parent.is_symlink():
            shutil.rmtree(folder)
        removed += 1
    print(f"Usunięte wygasłe sesje demo: {removed}")
