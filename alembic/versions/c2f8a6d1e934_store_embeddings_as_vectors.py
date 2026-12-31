"""store face embeddings as pgvector vectors + index the registered faces

Needs a PostgreSQL image that has pgvector (Docker/Dockerfile.db).

Revision ID: c2f8a6d1e934
Revises: b7c41e9d2f60
Create Date: 2026-12-31 18:00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'c2f8a6d1e934'
down_revision: Union[str, None] = 'b7c41e9d2f60'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # The numbers stay the same, only the column type changes. A missing embedding may be a JSON null.
    for table in ("profile_photo", "detected_faces"):
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN embedding TYPE vector(512) "
            "USING NULLIF(embedding, 'null'::jsonb)::text::vector(512)"
        )

    op.create_index(
        "ix_profile_photo_embedding", "profile_photo", ["embedding"],
        postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_profile_photo_embedding", table_name="profile_photo")
    for table in ("profile_photo", "detected_faces"):
        op.execute(f"ALTER TABLE {table} ALTER COLUMN embedding TYPE jsonb USING embedding::text::jsonb")
