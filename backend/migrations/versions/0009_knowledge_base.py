"""Fix the label vector size for bge-m3, index it, and keep the passage URL (MED-29)

Revision ID: 0009
Revises: 0008b
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("label_chunks", sa.Column("source_url", sa.String(length=300), nullable=True))
    op.add_column("label_chunks", sa.Column("content_hash", sa.String(length=64), nullable=True))
    # Vectors of an unknown size cannot be converted, so any stored ones are dropped.
    op.execute("UPDATE label_chunks SET embedding = NULL")
    op.execute("ALTER TABLE label_chunks ALTER COLUMN embedding TYPE vector(1024)")
    op.create_index(
        "ix_label_chunks_embedding",
        "label_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_label_chunks_embedding", table_name="label_chunks")
    op.execute("ALTER TABLE label_chunks ALTER COLUMN embedding TYPE vector")
    op.drop_column("label_chunks", "content_hash")
    op.drop_column("label_chunks", "source_url")
