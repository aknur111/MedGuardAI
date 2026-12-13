"""Keep the model's entity suggestions and the doctor's answer to each (MED-34)

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "entity_suggestions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("visit_id", sa.Integer(), nullable=False),
        sa.Column("visit_version", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("text", sa.String(length=300), nullable=False),
        sa.Column("dose", sa.String(length=100), nullable=True),
        sa.Column("frequency", sa.String(length=100), nullable=True),
        sa.Column("drug_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=16), nullable=True),
        sa.Column("decision", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("history_entry_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decision in ('pending', 'confirm', 'edit', 'reject')",
            name=op.f("ck_entity_suggestions_decision_value"),
        ),
        sa.ForeignKeyConstraint(
            ["drug_id"], ["drugs.id"], name=op.f("fk_entity_suggestions_drug_id_drugs")
        ),
        sa.ForeignKeyConstraint(
            ["history_entry_id"],
            ["history_entries.id"],
            name=op.f("fk_entity_suggestions_history_entry_id_history_entries"),
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"], ["visits.id"], name=op.f("fk_entity_suggestions_visit_id_visits")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entity_suggestions")),
    )
    op.create_index(op.f("ix_entity_suggestions_visit_id"), "entity_suggestions", ["visit_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_entity_suggestions_visit_id"), table_name="entity_suggestions")
    op.drop_table("entity_suggestions")
