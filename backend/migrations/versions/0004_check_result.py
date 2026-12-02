"""Keep the whole safety check result with the prescription and its alerts

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TEXT_COLUMNS = {
    "rule_code": sa.String(length=32),
    "conflicting_item": sa.String(length=300),
    "mechanism": sa.Text(),
    "recommendation": sa.Text(),
    "source": sa.String(length=200),
    "source_version": sa.String(length=50),
}


def upgrade() -> None:
    op.add_column("prescriptions", sa.Column("check_summary", sa.String(length=30), nullable=True))
    op.add_column("prescriptions", sa.Column("dose_status", sa.String(length=30), nullable=True))
    op.add_column("prescriptions", sa.Column("check_gaps", sa.JSON(), nullable=True))
    # The defaults only fill rows that already exist; the model has none.
    for name, kind in TEXT_COLUMNS.items():
        op.add_column("alerts", sa.Column(name, kind, nullable=False, server_default=""))
        op.alter_column("alerts", name, server_default=None)
    op.add_column(
        "alerts",
        sa.Column("source_date", sa.Date(), nullable=False, server_default=sa.text("current_date")),
    )
    op.alter_column("alerts", "source_date", server_default=None)


def downgrade() -> None:
    op.drop_column("alerts", "source_date")
    for name in TEXT_COLUMNS:
        op.drop_column("alerts", name)
    op.drop_column("prescriptions", "check_gaps")
    op.drop_column("prescriptions", "dose_status")
    op.drop_column("prescriptions", "check_summary")
