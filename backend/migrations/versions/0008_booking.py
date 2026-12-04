"""Remove slots without deleting them and link questionnaire entries to their booking

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("slots", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("uq_slots_doctor_start", "slots", type_="unique")
    op.create_index(
        "uq_slots_doctor_start",
        "slots",
        ["doctor_id", "starts_at"],
        unique=True,
        postgresql_where=sa.text("removed_at is null"),
    )
    op.add_column("history_entries", sa.Column("appointment_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_history_entries_appointment_id_appointments"),
        "history_entries",
        "appointments",
        ["appointment_id"],
        ["id"],
    )
    op.create_index(
        op.f("ix_history_entries_appointment_id"), "history_entries", ["appointment_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_history_entries_appointment_id"), table_name="history_entries")
    op.drop_constraint(
        op.f("fk_history_entries_appointment_id_appointments"),
        "history_entries",
        type_="foreignkey",
    )
    op.drop_column("history_entries", "appointment_id")
    op.drop_index("uq_slots_doctor_start", table_name="slots")
    # Removed slots have no meaning in the earlier schema. Those never booked can go.
    op.execute(
        "delete from slots where removed_at is not null "
        "and id not in (select slot_id from appointments)"
    )
    op.create_unique_constraint("uq_slots_doctor_start", "slots", ["doctor_id", "starts_at"])
    op.drop_column("slots", "removed_at")
