"""Let history entries be withdrawn or replaced, and keep one profile per phone

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _allow(*statuses: str) -> None:
    op.drop_constraint(op.f("ck_history_entries_entry_status"), "history_entries", type_="check")
    values = ", ".join(f"'{status}'" for status in statuses)
    op.create_check_constraint(
        op.f("ck_history_entries_entry_status"), "history_entries", f"status in ({values})"
    )


def upgrade() -> None:
    _allow("active", "rejected", "withdrawn")
    op.add_column("history_entries", sa.Column("replaces_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_history_entries_replaces_id_history_entries"),
        "history_entries",
        "history_entries",
        ["replaces_id"],
        ["id"],
    )
    op.create_index("uq_patients_phone", "patients", ["phone"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_patients_phone", table_name="patients")
    op.drop_constraint(
        op.f("fk_history_entries_replaces_id_history_entries"),
        "history_entries",
        type_="foreignkey",
    )
    op.drop_column("history_entries", "replaces_id")
    # Withdrawn entries must not come back into the safety check.
    op.execute("update history_entries set status = 'rejected' where status = 'withdrawn'")
    _allow("active", "rejected")
