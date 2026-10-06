"""obligations_documentaire_sources : les articles qui fondent une obligation

Service 1.1.17 — `document_audit_agent`, contrôle C-01.

Une obligation peut reposer sur plusieurs articles (la durée de la société :
C. com. L210-2, C. civ. 1835 et 1838). Une seule colonne `legal_text_id` dans
`obligations_documentaire` n'aurait permis qu'un article ; une ligne par couple
aurait dupliqué l'obligation, donc l'anomalie. D'où une table de liaison :

- `obligations_documentaire` : une ligne par obligation (inchangée) ;
- `obligations_documentaire_sources` : une ligne par article qui la fonde, avec
  la phrase exacte de l'article (`extrait_source`) qui permet à n'importe qui de
  vérifier l'obligation sur le texte officiel.

`legal_text_id` pointe vers `legal_texts` (texte brut issu de Légifrance) :
RESTRICT, pour qu'on ne puisse pas supprimer un article qui fonde encore une
obligation. Supprimer une obligation supprime ses sources (CASCADE).

Revision ID: c5e1b8a2d703
Revises: a4c9e7d1b560
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c5e1b8a2d703"
down_revision = "a4c9e7d1b560"
branch_labels = None
depends_on = None

T = "obligations_documentaire_sources"


def upgrade() -> None:
    op.create_table(
        T,
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("obligation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legal_text_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("extrait_source", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["obligation_id"], ["obligations_documentaire.id"],
            ondelete="CASCADE", name="fk_oblig_sources_obligation",
        ),
        sa.ForeignKeyConstraint(
            ["legal_text_id"], ["legal_texts.id"],
            ondelete="RESTRICT", name="fk_oblig_sources_legal_text",
        ),
        sa.UniqueConstraint("obligation_id", "legal_text_id", name="uq_oblig_sources_obligation_article"),
    )
    op.create_index("ix_oblig_sources_obligation_id", T, ["obligation_id"])
    op.create_index("ix_oblig_sources_legal_text_id", T, ["legal_text_id"])


def downgrade() -> None:
    op.drop_index("ix_oblig_sources_legal_text_id", table_name=T)
    op.drop_index("ix_oblig_sources_obligation_id", table_name=T)
    op.drop_table(T)
