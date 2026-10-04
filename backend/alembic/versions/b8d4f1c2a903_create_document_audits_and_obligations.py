"""create document_audits / document_audit_anomalies / obligations_documentaire

Phase 0 du chantier d'analyse des documents générés (service 1.1.17).
Trois tables, et le contrat de données qui les remplit
(`agents/document_audit_agent/`).

## Pourquoi 3 tables et pas 4

Une quatrième table était prévue : le cache des contenus juridiques derivés par
LLM (risques de clauses, doctrine de résolution de conflit). Elle n'est PAS
creee ici, volontairement : elle ne sert qu'aux contrôles LLM (phase 5), et la
creer maintenant serait du modele sans usage. Elle sera une migration dediee,
avec son propre clé d'invalidation.

## `document_audits` est UN rapport par VERSION de document

Pas par document. Un audit est un constat sur un PDF figé ; régénérer le
document produit une version 2, donc un rapport distinct, et les deux restent
comparables (« 5 anomalies résolues, 2 nouvelles »). Rattaché à
`documents.id`, le rapport du premier renouvellement aurait écrasé le
premier — et la comparaison, qui est le seul intérêt de l'analyse, serait
impossible.

## Aucun verdict n'est stocké

Ni verdict, ni score, ni « top 3 ». Le champ `perimetre` tient ce qui a été
vérifié, y compris ce qui n'a pas pu l'être. Un verdict est une conclusion que
l'utilisateur ne peut pas vérifier : il le lira, conclura que tout est bon, et
cessera de chercher. C'est le risque dominant de l'exercice.

`compteurs` est un JSONB recalculé à la lecture depuis les anomalies : un
compteur écrit à la main désaynchronise de la liste et affiche un total faux.

## `obligations_documentaire` : deux checklists, une table

`inpi_greffe` (« le greffe va-t-il l'accepter ? ») et `code_commerce` (« est-ce
légal ? ») ont la même forme et sont consommées par le même contrôle C-01 ; ce
qui les distingue tient dans `source_verification` et `gravite_si_manquante`.
Deux tables obligeraient à dupliquer la structure ET le contrôle.

Le modèle Bpifrance n'en fait PAS partie : Wink génère depuis ce modèle, donc
l'utiliser comme référentiel serait circulaire, et le modèle dit lui-même ne pas
se substituer aux conseils juridiques.

## `statut_contenu` sans gate de relecture

Le chantier n'a pas de juriste pour relire ces checklists. Le champ trace la
provenance mais ne conditionne rien : pas de statuts « non validés » exclus.
Une checklist non relue mais affichée, avec sa base légale et sa référence
externe, vaut mieux qu'une checklist exacte mais invisible.

Revision ID: b8d4f1c2a903
Revises: f2c3d4e5a6b7
Create Date: 2026-09-27 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b8d4f1c2a903"
down_revision: Union[str, Sequence[str], None] = "f2c3d4e5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # ------------------------------------------------------- document_audits
    op.create_table(
        "document_audits",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_type", sa.String(length=40), nullable=False),
        sa.Column("statut", sa.String(length=20), server_default="en_cours", nullable=False),
        sa.Column("perimetre", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("compteurs", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("analyse_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("duree_ms", sa.Integer(), nullable=True),
        sa.Column("message_statut", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_version_id"], ["document_versions.id"],
            ondelete="CASCADE", name="fk_document_audits_document_version_id",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_version_id", name="uq_document_audits_version"),
    )
    op.create_index("ix_document_audits_document_version_id", "document_audits", ["document_version_id"])

    # --------------------------------------------- document_audit_anomalies
    op.create_table(
        "document_audit_anomalies",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("audit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("code_controle", sa.String(length=10), nullable=False),
        sa.Column("cible_type", sa.String(length=20), nullable=False),
        sa.Column("cible", sa.String(length=255), nullable=True),
        sa.Column("cible_libelle", sa.String(length=255), nullable=True),
        sa.Column("gravite", sa.String(length=20), nullable=False),
        sa.Column("message_court", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("base_legale", sa.Text(), nullable=True),
        sa.Column("champ", sa.String(length=255), nullable=True),
        sa.Column("valeur_actuelle", sa.Text(), nullable=True),
        sa.Column("correction_proposee", sa.Text(), nullable=True),
        sa.Column("reformulation_proposee", sa.Text(), nullable=True),
        sa.Column("qui_intervient", sa.String(length=20), nullable=True),
        sa.Column("regle_resolution", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=20), server_default=sa.text("'code'"), nullable=False),
        sa.Column("confiance", sa.String(length=20), server_default=sa.text("'moyenne'"), nullable=False),
        sa.Column("incertitude", sa.Text(), nullable=True),
        sa.Column("statut", sa.String(length=20), server_default=sa.text("'ouvert'"), nullable=False),
        sa.Column("signalee_fausse_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signalee_fausse_motif", sa.Text(), nullable=True),
        sa.Column("decidee_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valeur_a_appliquer", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("notes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["audit_id"], ["document_audits.id"],
            ondelete="CASCADE", name="fk_document_audit_anomalies_audit_id",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("audit_id", "code", "cible", name="uq_doc_audit_anon"),
        sa.CheckConstraint("gravite IN ('bloquant','important','mineur')", name="ck_doc_audit_anon_gravite"),
        sa.CheckConstraint("source IN ('code','llm','les_deux')", name="ck_doc_audit_anon_source"),
        sa.CheckConstraint("confiance IN ('haute','moyenne','faible')", name="ck_doc_audit_anon_confiance"),
        sa.CheckConstraint(
            "statut IN ('ouvert','corrigee','signalee_fausse','ignoree')",
            name="ck_doc_audit_anon_statut",
        ),
    )
    op.create_index("ix_document_audit_anomalies_audit_id", "document_audit_anomalies", ["audit_id"])
    op.create_index(
        "ix_doc_audit_anon_audit", "document_audit_anomalies", ["audit_id", "gravite"]
    )
    op.create_index(
        "ix_doc_audit_anon_cible", "document_audit_anomalies", ["audit_id", "cible"]
    )
    op.create_index(
        "ix_doc_audit_anon_controle", "document_audit_anomalies", ["audit_id", "code_controle"]
    )

    # ------------------------------------------- obligations_documentaire
    # knowledge_base : c'est du contenu de référence, pas de la donnée projet.
    op.create_table(
        "obligations_documentaire",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_type", sa.String(length=40), nullable=False),
        sa.Column("obligation", sa.Text(), nullable=False),
        sa.Column("ancrage", sa.String(length=255), nullable=False),
        sa.Column("base_legale", sa.Text(), nullable=False),
        sa.Column("source_verification", sa.String(length=30), nullable=False),
        sa.Column("gravite_si_manquante", sa.String(length=20), server_default=sa.text("'important'"), nullable=False),
        sa.Column("reference_externe", sa.Text(), nullable=True),
        sa.Column("statut_contenu", sa.String(length=20), server_default=sa.text("'extrait_automatique'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_type", "source_verification", "ancrage",
            name="uq_obligations_documentaire",
        ),
        sa.CheckConstraint(
            "document_type IN ('statuts','pacte_fondateurs')",
            name="ck_obligations_document_type",
        ),
        sa.CheckConstraint(
            "source_verification IN ('inpi_greffe','code_commerce')",
            name="ck_obligations_source_verif",
        ),
        sa.CheckConstraint(
            "gravite_si_manquante IN ('bloquant','important','mineur')",
            name="ck_obligations_gravite",
        ),
    )
    op.create_index(
        "ix_obligations_documentaire_type",
        "obligations_documentaire",
        ["document_type", "source_verification"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_obligations_documentaire_type", table_name="obligations_documentaire")
    op.drop_table("obligations_documentaire")
    op.drop_index("ix_doc_audit_anon_controle", table_name="document_audit_anomalies")
    op.drop_index("ix_doc_audit_anon_cible", table_name="document_audit_anomalies")
    op.drop_index("ix_doc_audit_anon_audit", table_name="document_audit_anomalies")
    op.drop_index("ix_document_audit_anomalies_audit_id", table_name="document_audit_anomalies")
    op.drop_table("document_audit_anomalies")
    op.drop_index("ix_document_audits_document_version_id", table_name="document_audits")
    op.drop_table("document_audits")
