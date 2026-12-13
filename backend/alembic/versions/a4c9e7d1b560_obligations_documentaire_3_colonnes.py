"""obligations_documentaire : 3 colonnes (spec, option B)

Service 1.1.17 — `document_audit_agent`, contrôle C-01.

La spec retient une table minimale : `document_type`, `obligation`,
`base_legale`. Les colonnes `ancrage`, `gravite_si_manquante`,
`source_verification`, `reference_externe` et `statut_contenu` de la première
version sont supprimées :

- pas d'ancrage : C-01 demande au LLM *où* l'obligation est traitée, il ne la
  cherche pas à un endroit prédéfini du gabarit ;
- pas de gravité stockée : c'est un jugement du LLM (repli « important ») ;
- pas de `source_verification` : une seule checklist (code de commerce / code
  civil) en v1 ; le greffe n'est pas dans le périmètre ;
- pas de `statut_contenu` : aucun gate de relecture n'existe.

`document_type` est limité à `statuts` : un pacte n'a pas d'obligation légale
de contenu (jamais de famille LEG).

La table est vide avant cette migration (jamais alimentée) : les lignes
éventuelles sont supprimées, leur ancien format ne se convertit pas.

Revision ID: a4c9e7d1b560
Revises: f3a8d2c6b1e4
"""
import sqlalchemy as sa
from alembic import op

revision = "a4c9e7d1b560"
down_revision = "f3a8d2c6b1e4"
branch_labels = None
depends_on = None

T = "obligations_documentaire"


def upgrade() -> None:
    op.execute(f"DELETE FROM {T}")
    op.drop_index("ix_obligations_documentaire_type", table_name=T)
    op.drop_constraint("uq_obligations_documentaire", T, type_="unique")
    op.drop_constraint("ck_obligations_source_verif", T, type_="check")
    op.drop_constraint("ck_obligations_gravite", T, type_="check")
    op.drop_constraint("ck_obligations_document_type", T, type_="check")
    for colonne in (
        "ancrage",
        "source_verification",
        "gravite_si_manquante",
        "reference_externe",
        "statut_contenu",
    ):
        op.drop_column(T, colonne)
    op.create_check_constraint("ck_obligations_document_type", T, "document_type IN ('statuts')")
    op.create_unique_constraint("uq_obligations_documentaire", T, ["document_type", "obligation"])
    op.create_index("ix_obligations_documentaire_type", T, ["document_type"])


def downgrade() -> None:
    op.execute(f"DELETE FROM {T}")
    op.drop_index("ix_obligations_documentaire_type", table_name=T)
    op.drop_constraint("uq_obligations_documentaire", T, type_="unique")
    op.drop_constraint("ck_obligations_document_type", T, type_="check")
    op.add_column(T, sa.Column("ancrage", sa.String(255), nullable=False))
    op.add_column(T, sa.Column("source_verification", sa.String(30), nullable=False))
    op.add_column(
        T,
        sa.Column("gravite_si_manquante", sa.String(20), server_default=sa.text("'important'"), nullable=False),
    )
    op.add_column(T, sa.Column("reference_externe", sa.Text(), nullable=True))
    op.add_column(
        T,
        sa.Column("statut_contenu", sa.String(20), server_default=sa.text("'extrait_automatique'"), nullable=False),
    )
    op.create_check_constraint(
        "ck_obligations_document_type", T, "document_type IN ('statuts','pacte_fondateurs')"
    )
    op.create_check_constraint(
        "ck_obligations_source_verif", T, "source_verification IN ('inpi_greffe','code_commerce')"
    )
    op.create_check_constraint(
        "ck_obligations_gravite", T, "gravite_si_manquante IN ('bloquant','important','mineur')"
    )
    op.create_unique_constraint(
        "uq_obligations_documentaire", T, ["document_type", "source_verification", "ancrage"]
    )
    op.create_index("ix_obligations_documentaire_type", T, ["document_type", "source_verification"])
