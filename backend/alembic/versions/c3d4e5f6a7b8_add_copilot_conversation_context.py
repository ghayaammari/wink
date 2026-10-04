"""add context metadata to project copilot conversations

Revision ID: c3d4e5f6a7b8
Revises: b8e1f3a5c7d9
Create Date: 2026-09-25 00:00:00.000000

Phase 1 du ContractCopilotAgent : une conversation peut avoir un theme
principal et plusieurs topics dans ses messages, sans contrainte d'unicite sur
le theme. `document_session_id` est optionnel et relie une conversation a une
session de generation de document ; la propriete du projet est verifiee par le
service applicatif avant utilisation.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b8e1f3a5c7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "project_copilot_conversations",
        sa.Column(
            "primary_topic",
            sa.String(length=40),
            nullable=False,
            server_default="general",
        ),
    )
    op.add_column(
        "project_copilot_conversations",
        sa.Column(
            "topics",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[\"general\"]'::jsonb"),
        ),
    )
    op.add_column(
        "project_copilot_conversations",
        sa.Column(
            "document_session_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_project_copilot_conversations_document_session_id",
        "project_copilot_conversations",
        "document_generation_sessions",
        ["document_session_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_project_copilot_conversations_document_session_id",
        "project_copilot_conversations",
        ["document_session_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_project_copilot_conversations_document_session_id",
        table_name="project_copilot_conversations",
    )
    op.drop_constraint(
        "fk_project_copilot_conversations_document_session_id",
        "project_copilot_conversations",
        type_="foreignkey",
    )
    op.drop_column("project_copilot_conversations", "document_session_id")
    op.drop_column("project_copilot_conversations", "topics")
    op.drop_column("project_copilot_conversations", "primary_topic")
