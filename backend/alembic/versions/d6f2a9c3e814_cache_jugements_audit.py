"""cache_jugements_audit : cache des réponses LLM de l'audit documentaire

Service 1.1.17 — contrôles LLM de `document_audit_agent` (C-01, puis C-11).

Un appel LLM n'est pas parfaitement déterministe : sans cache, deux audits de la
même version pourraient donner deux rapports différents (spec 1-P.1). La clé est
`sha256(document_version_id | identifiant | version_prompt)` ; la version du
prompt y figure, donc un prompt modifié invalide les anciennes réponses sans
purge. Table volontairement générique (aucune colonne propre à un contrôle).

Revision ID: d6f2a9c3e814
Revises: c5e1b8a2d703
"""
import sqlalchemy as sa
from alembic import op

revision = "d6f2a9c3e814"
down_revision = "c5e1b8a2d703"
branch_labels = None
depends_on = None

T = "cache_jugements_audit"


def upgrade() -> None:
    op.create_table(
        T,
        sa.Column("cle", sa.String(64), nullable=False),
        sa.Column("valeur", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("cle", name="pk_cache_jugements_audit"),
    )


def downgrade() -> None:
    op.drop_table(T)
