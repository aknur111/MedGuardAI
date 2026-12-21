"""Version visit notes and remember which visit a history entry came from

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "visit_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("visit_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"], ["visits.id"], name=op.f("fk_visit_versions_visit_id_visits")
        ),
        sa.ForeignKeyConstraint(
            ["doctor_id"], ["doctors.id"], name=op.f("fk_visit_versions_doctor_id_doctors")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_visit_versions")),
        sa.UniqueConstraint("visit_id", "version", name="uq_visit_versions_number"),
    )
    op.create_index(op.f("ix_visit_versions_visit_id"), "visit_versions", ["visit_id"])
    op.add_column("history_entries", sa.Column("visit_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_history_entries_visit_id_visits"),
        "history_entries",
        "visits",
        ["visit_id"],
        ["id"],
    )
    op.create_index(op.f("ix_history_entries_visit_id"), "history_entries", ["visit_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_history_entries_visit_id"), table_name="history_entries")
    op.drop_constraint(
        op.f("fk_history_entries_visit_id_visits"), "history_entries", type_="foreignkey"
    )
    op.drop_column("history_entries", "visit_id")
    op.drop_index(op.f("ix_visit_versions_visit_id"), table_name="visit_versions")
    op.drop_table("visit_versions")
