"""One invariant for ORM, bulk SQL and freshly provisioned tenants."""

import re
from sqlalchemy import text

def attach_visit_rule(connection, schema):
    assert schema == "public" or re.fullmatch(r"tenant_[a-f0-9]{32}", schema or "")
    exists = connection.execute(
        text("""SELECT 1 FROM pg_trigger t
        JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname=:schema AND c.relname='service_job'
        AND t.tgname='trg_force_service_job_visit_scheduled' """),
        {"schema": schema},
    ).scalar()
    if not exists:
        connection.execute(
            text(
                "CREATE TRIGGER trg_force_service_job_visit_scheduled "
                'BEFORE INSERT OR UPDATE OF completed, set_id, visit_scheduled ON "'
                + schema
                + '".service_job '
                "FOR EACH ROW EXECUTE FUNCTION public.force_service_job_visit_scheduled()"
            )
        )

def install_visit_rule(connection, schemas):
    connection.execute(
        text("""CREATE OR REPLACE FUNCTION public.force_service_job_visit_scheduled()
        RETURNS trigger LANGUAGE plpgsql AS $function$
        BEGIN
            NEW.visit_scheduled := (NEW.completed IS TRUE OR NEW.set_id IS NOT NULL);
            RETURN NEW;
        END;
        $function$""")
    )
    for schema in schemas:
        attach_visit_rule(connection, schema)
