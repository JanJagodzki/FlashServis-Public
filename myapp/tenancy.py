"""PostgreSQL tenant isolation, including legacy raw SQL and photo storage.

Every transaction gets exactly one business schema, with NO public fallback.
Identity tables are explicitly qualified. Tenant choice never comes from URLs.
"""

import os
import re
import secrets
from contextvars import ContextVar
from datetime import datetime, timezone
from flask import current_app, has_request_context, session
from sqlalchemy import event, text, MetaData
from sqlalchemy.orm import Session
from myapp import db

maintenance_schema = ContextVar("flashservis_maintenance_schema", default=None)

class SaaSAccount(db.Model):
    __tablename__ = "saas_accounts"
    __table_args__ = {"schema": "public"}
    user_id = db.Column(db.Integer, db.ForeignKey("public.users.id"), primary_key=True)
    schema_name = db.Column(db.String(64), unique=True, nullable=False)
    company = db.Column(db.String(180), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    plan = db.Column(db.String(20), nullable=False, default="basic")
    requested_plan = db.Column(db.String(20), nullable=False, default="basic")
    created_at = db.Column(
        db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class AuthAttempt(db.Model):
    __tablename__ = "saas_auth_attempts"
    __table_args__ = {"schema": "public"}
    key = db.Column(db.String(64), primary_key=True)
    count = db.Column(db.Integer, nullable=False)
    window = db.Column(db.BigInteger, nullable=False)

def checked_schema(value):
    if value == "public" or re.fullmatch(r"tenant_[a-f0-9]{32}", value or ""):
        return value
    raise RuntimeError("Unassigned or invalid tenant; refusing business data access")

@event.listens_for(Session, "after_begin")
def isolate_transaction(orm_session, transaction, connection):
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Flashserwis tenant isolation requires PostgreSQL")
    # Used only by explicitly scoped CLI maintenance and tests, never request input.
    if not has_request_context():
        schema = maintenance_schema.get()
    else:
        schema = None
    if has_request_context():
        uid = session.get("_user_id")
        if uid and str(uid).isdigit():
            schema = connection.execute(
                text(
                    "SELECT a.schema_name FROM public.saas_accounts a "
                    "JOIN public.users u ON u.id=a.user_id WHERE a.user_id=:uid"
                ),
                {"uid": int(uid)},
            ).scalar_one_or_none()
    if schema:
        search_path = checked_schema(schema)
    else:
        search_path = "pg_catalog"
    connection.execute(
        text("SELECT set_config('search_path', :schema, true)"), {"schema": search_path}
    )

def tenant_schema():
    from flask_login import current_user

    if not current_user.is_authenticated:
        from flask import abort

        abort(401)
    account = db.session.get(SaaSAccount, int(current_user.id))
    if account is None:
        from flask import abort

        abort(403)
    return checked_schema(account.schema_name)

def photo_root():
    schema = tenant_schema()
    root = current_app.config["CLIENT_PHOTO_ROOT"]
    # Preserve every legacy path for the original account, with no copy or destructive migration.
    if schema == "public":
        return root
    return os.path.join(root, "tenants", schema)

def provision_tenant(connection, schema):
    checked_schema(schema)
    if schema == "public":
        raise ValueError("Cannot provision the legacy schema")
    connection.execute(text('CREATE SCHEMA "' + schema + '"'))
    metadata = MetaData()
    for table in list(db.metadata.sorted_tables):
        if table.schema is None:
            table.to_metadata(metadata, schema=schema)
    metadata.create_all(connection)
    # This legacy table is used by SQL rather than an ORM model.
    connection.execute(
        text(
            '''CREATE TABLE "'''
            + schema
            + """".service_payments (
        id BIGSERIAL PRIMARY KEY, service_job_id BIGINT NOT NULL UNIQUE,
        completed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        transfer BOOLEAN NOT NULL DEFAULT false, due_date DATE,
        settled BOOLEAN NOT NULL DEFAULT false)"""
        )
    )
    from myapp.service_rules import attach_visit_rule

    attach_visit_rule(connection, schema)

def new_schema_name():
    return "tenant_" + secrets.token_hex(16)
