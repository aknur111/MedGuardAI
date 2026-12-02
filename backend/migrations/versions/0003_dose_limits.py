"""Add dose_limits and rules.other_drug_class for the Drug Safety Engine

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("rules", sa.Column("other_drug_class", sa.String(length=100), nullable=True))
    op.create_table(
        "dose_limits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("drug_id", sa.Integer(), nullable=False),
        sa.Column("min_age_years", sa.Integer(), nullable=False),
        sa.Column("max_age_years", sa.Integer(), nullable=True),
        sa.Column("max_single_mg", sa.Float(), nullable=False),
        sa.Column("max_daily_mg", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=200), nullable=False),
        sa.Column("source_version", sa.String(length=50), nullable=False),
        sa.Column("source_date", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "max_single_mg > 0 and max_daily_mg > 0",
            name=op.f("ck_dose_limits_positive_limits"),
        ),
        sa.ForeignKeyConstraint(
            ["drug_id"], ["drugs.id"], name=op.f("fk_dose_limits_drug_id_drugs")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dose_limits")),
    )
    op.create_index(op.f("ix_dose_limits_drug_id"), "dose_limits", ["drug_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_dose_limits_drug_id"), table_name="dose_limits")
    op.drop_table("dose_limits")
    op.drop_column("rules", "other_drug_class")
