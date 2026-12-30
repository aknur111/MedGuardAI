"""One decision per alert, enforced by the database

The revision id sits between 0008 and the next number on purpose: it can be applied
before any migration that was written on top of 0008 (only that migration's
down_revision needs to point here).

Revision ID: 0008b
Revises: 0008
"""

from alembic import op

revision = "0008b"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_decisions_alert_id", "decisions", ["alert_id"])


def downgrade() -> None:
    op.drop_constraint("uq_decisions_alert_id", "decisions", type_="unique")
