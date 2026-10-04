"""add article reference to document templates

Revision ID: f6b7c8d9e0f1
Revises: c3d4e5f6a7b8
Create Date: 2026-09-25 00:00:00.000000

La colonne est volontairement nullable : elle sera renseignee par les deux
scripts de backfill cibles aux squelettes Pacte et Statuts. Elle ne relie pas
le document a une session de generation et ne remplace pas `code_section`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "f6b7c8d9e0f1"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "document_templates",
        sa.Column("article_reference", sa.String(length=80), nullable=True),
    )
    op.create_index(
        "ix_document_templates_document_type_article_reference",
        "document_templates",
        ["document_type", "article_reference"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_templates_document_type_article_reference",
        table_name="document_templates",
    )
    op.drop_column("document_templates", "article_reference")
