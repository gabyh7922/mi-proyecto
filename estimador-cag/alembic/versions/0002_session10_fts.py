"""Full-text search: columna tsvector generada + índice GIN sobre chunks.content.

Corpus en español -> configuración 'spanish' para que el stemming y las
stopwords sean correctos. Los términos que el diccionario no reconoce
(nombres propios, tecnologías en inglés como "Stripe" u "OAuth") pasan casi
intactos, que es justo lo que la rama léxica necesita para discriminarlos.

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-12
"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE chunks
        ADD COLUMN content_tsv tsvector
        GENERATED ALWAYS AS (to_tsvector('spanish', content)) STORED
        """
    )
    op.create_index(
        "ix_chunks_content_tsv", "chunks", ["content_tsv"], postgresql_using="gin"
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_content_tsv", table_name="chunks")
    op.drop_column("chunks", "content_tsv")
