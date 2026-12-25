"""fresh initial

Revision ID: d5eababb623c
Revises:
Create Date: 2025-08-18 10:40:04.426352

"""

from alembic import op
import sqlalchemy as sa

revision = "d5eababb623c"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():

    op.create_table(
        "client",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("phone2", sa.String(length=50), nullable=True),
        sa.Column("phone3", sa.String(length=50), nullable=True),
        sa.Column("email", sa.String(length=100), nullable=True),
        sa.Column("address", sa.String(length=200), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.Column("voivodeship", sa.String(length=100), nullable=True),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column("place_id", sa.String(length=200), nullable=True),
        sa.Column("last_service", sa.Date(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("coordinates", sa.String(length=100), nullable=True),
        sa.Column("service_interval", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="Aktywny", nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["client.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "equipment_template",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("eq_type", sa.String(length=50), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "geo_entry",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "service_set",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_complete", sa.Boolean(), nullable=True),
        sa.Column("starting_point_text", sa.String(length=255), nullable=True),
        sa.Column("starting_point_coords", sa.String(length=50), nullable=True),
        sa.Column("ending_point", sa.String(length=200), nullable=True),
        sa.Column("search_query", sa.String(length=255), nullable=True),
        sa.Column("search_voivodeship", sa.String(length=100), nullable=True),
        sa.Column("search_county", sa.String(length=100), nullable=True),
        sa.Column("search_date_from", sa.Date(), nullable=True),
        sa.Column("search_date_to", sa.Date(), nullable=True),
        sa.Column("execution_date", sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "client_photo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("file_path", sa.String(length=255), nullable=False),
        sa.Column("upload_date", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["client.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "equipment",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("eq_type", sa.String(length=50), nullable=True),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("service_general", sa.Boolean(), nullable=True),
        sa.Column("service_general_cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("service_upper", sa.Boolean(), nullable=True),
        sa.Column("service_upper_cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("service_lower", sa.Boolean(), nullable=True),
        sa.Column("service_lower_cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("service_interval", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["client.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "service_record",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=True),
        sa.Column("paid", sa.Boolean(), nullable=True),
        sa.Column("visit_scheduled", sa.Boolean(), nullable=True),
        sa.Column("service_cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["client.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "set_clients",
        sa.Column("set_id", sa.Integer(), nullable=True),
        sa.Column("client_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["client.id"],
        ),
        sa.ForeignKeyConstraint(
            ["set_id"],
            ["service_set.id"],
        ),
    )
    op.create_table(
        "template_description",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("interval", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["equipment_template.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "equipment_assignment",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("equipment_id", sa.Integer(), nullable=False),
        sa.Column("custom_interval", sa.Integer(), nullable=True),
        sa.Column("custom_cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("service_general_override", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["client.id"],
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "service_description",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("equipment_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("interval", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["client.id"],
        ),
        sa.ForeignKeyConstraint(["equipment_id"], ["equipment.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "service_job",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("equipment_id", sa.Integer(), nullable=False),
        sa.Column("set_id", sa.Integer(), nullable=True),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("visit_scheduled", sa.Boolean(), nullable=True),
        sa.Column("completed", sa.Boolean(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("service_description_id", sa.Integer(), nullable=True),
        sa.Column("kp_order", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["client.id"],
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.id"],
        ),
        sa.ForeignKeyConstraint(
            ["service_description_id"],
            ["service_description.id"],
        ),
        sa.ForeignKeyConstraint(
            ["set_id"],
            ["service_set.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("service_job", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_service_job_kp_order"), ["kp_order"], unique=False
        )

    op.create_table(
        "service_line",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.ForeignKeyConstraint(["job_id"], ["service_job.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade():

    op.drop_table("service_line")
    with op.batch_alter_table("service_job", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_service_job_kp_order"))

    op.drop_table("service_job")
    op.drop_table("service_description")
    op.drop_table("equipment_assignment")
    op.drop_table("template_description")
    op.drop_table("set_clients")
    op.drop_table("service_record")
    op.drop_table("equipment")
    op.drop_table("client_photo")
    op.drop_table("user")
    op.drop_table("service_set")
    op.drop_table("geo_entry")
    op.drop_table("equipment_template")
    op.drop_table("client")
