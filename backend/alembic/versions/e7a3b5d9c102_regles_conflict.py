"""regles_conflict + regles_conflict_sources : règles d'interprétation entre clauses

Service 1.1.17 — `document_audit_agent`, contrôle C-11 (INT-3).

- `regles_conflict` : une ligne par règle (clé fermée `code_regle`), avec la
  description affichée à l'utilisateur, un exemple pour le prompt et une
  `base_legale` NULLABLE (principes de doctrine sans article précis) ;
- `regles_conflict_sources` : les articles de `legal_texts` qui fondent la règle,
  avec la phrase exacte (`extrait_source`). Même schéma que
  `obligations_documentaire_sources` ; une règle peut n'avoir aucune source.

Pas de CHECK sur `code_regle` : la liste des clés vit dans le code
(`CODES_REGLE_CONFLICT`), un CHECK obligerait à une migration à chaque ajout.

Revision ID: e7a3b5d9c102
Revises: d6f2a9c3e814
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e7a3b5d9c102"
down_revision = "d6f2a9c3e814"
branch_labels = None
depends_on = None

T = "regles_conflict"
TS = "regles_conflict_sources"


def upgrade() -> None:
    op.create_table(
        T,
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code_regle", sa.String(40), nullable=False),
        sa.Column("description_regle", sa.Text(), nullable=False),
        sa.Column("exemple", sa.Text(), nullable=False),
        sa.Column("base_legale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_regle", name="uq_regles_conflict_code_regle"),
    )
    op.create_table(
        TS,
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("regle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legal_text_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("extrait_source", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["regle_id"], [f"{T}.id"], ondelete="CASCADE", name="fk_regles_conflict_sources_regle"
        ),
        sa.ForeignKeyConstraint(
            ["legal_text_id"], ["legal_texts.id"], ondelete="RESTRICT", name="fk_regles_conflict_sources_legal_text"
        ),
        sa.UniqueConstraint("regle_id", "legal_text_id", name="uq_regles_conflict_sources_regle_article"),
    )
    op.create_index("ix_regles_conflict_sources_regle_id", TS, ["regle_id"])
    op.create_index("ix_regles_conflict_sources_legal_text_id", TS, ["legal_text_id"])


def downgrade() -> None:
    op.drop_index("ix_regles_conflict_sources_legal_text_id", table_name=TS)
    op.drop_index("ix_regles_conflict_sources_regle_id", table_name=TS)
    op.drop_table(TS)
    op.drop_table(T)
