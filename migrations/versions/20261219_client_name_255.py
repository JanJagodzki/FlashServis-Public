"""Widen client names to match the application model.

Revision ID: 20261219_client_name_255
Revises: d5eababb623c
"""

from alembic import op

revision = "20261219_client_name_255"
down_revision = "d5eababb623c"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '3s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        DO $migration$
        DECLARE
            client_name record;
        BEGIN
            FOR client_name IN
                SELECT ns.nspname AS schema_name,
                       pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
                       collation_ns.nspname AS collation_schema,
                       cl.collname AS collation_name
                FROM pg_catalog.pg_namespace AS ns
                LEFT JOIN pg_catalog.pg_class AS t
                    ON t.relnamespace = ns.oid
                    AND t.relname = 'client'
                    AND t.relkind IN ('r', 'p')
                LEFT JOIN pg_catalog.pg_attribute AS a
                    ON a.attrelid = t.oid
                    AND a.attname = 'name'
                    AND a.attnum > 0
                    AND NOT a.attisdropped
                LEFT JOIN pg_catalog.pg_collation AS cl ON cl.oid = a.attcollation
                LEFT JOIN pg_catalog.pg_namespace AS collation_ns ON collation_ns.oid = cl.collnamespace
                WHERE ns.nspname = 'public' OR ns.nspname ~ '^tenant_[0-9a-f]{32}$'
                ORDER BY ns.nspname
            LOOP
                IF client_name.data_type = 'character varying(255)' THEN
                    CONTINUE;
                END IF;
                IF client_name.data_type IS DISTINCT FROM 'character varying(200)' THEN
                    RAISE EXCEPTION 'Unexpected type of %.client.name: %',
                        client_name.schema_name, client_name.data_type;
                END IF;
                EXECUTE pg_catalog.format(
                    'ALTER TABLE %I.client ALTER COLUMN name TYPE varchar(255) COLLATE %I.%I',
                    client_name.schema_name,
                    client_name.collation_schema,
                    client_name.collation_name
                );
            END LOOP;
        END
        $migration$;
    """)


def downgrade():

    raise NotImplementedError("Narrowing client names could truncate data.")
