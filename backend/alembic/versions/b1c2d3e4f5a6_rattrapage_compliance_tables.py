"""rattrapage: 17 tables compliance/AI Act/sector/gap/certification absentes

Contexte (constaté le 26/09/2026 sur `GET /projects/{id}/pitch`, puis
`/rgpd`, `/ai-act`, `/sector`, gap analysis, certification) :
`alembic/versions/` porte plusieurs têtes non fusionnées et la base n'a suivi
qu'une lignée. 15 révisions de la branche `c1a2b3c4d5e6` n'ont jamais été
jouées, dont 7 migrations `create_table` qui créent 20 tables au total.

Cette migration rejoue le DDL des 7 migrations d'origine, dans leur ÉTAT
FINAL (donc `project_rgpd_obligations` et `project_rgpd_obligations_history`
sont créées avec `lie_a_aipd`, ajouté après coup par `f1a2b3c4d5e6` — sans
quoi le modèle Python casse immédiatement sur une colonne absente) :

| table                              | migration d'origine        |
|------------------------------------|----------------------------|
| `compliance_data_profile`          | `e5f6a7b8c9d0`             |
| `project_rgpd_obligations`         | `e5f6a7b8c9d0` + `f1a2b3c4d5e6` |
| `project_rgpd_obligations_history` | `e5f6a7b8c9d0` + `f1a2b3c4d5e6` |
| `aipd_analyses`                    | `e5f6a7b8c9d0`             |
| `ai_act_data_profile`              | `f3a5b7c9d1e2`             |
| `project_ai_act_classification`    | `f3a5b7c9d1e2`             |
| `project_ai_act_obligations`       | `f3a5b7c9d1e2`             |
| `project_ai_act_obligations_history`| `f3a5b7c9d1e2`            |
| `project_sector_detection`         | `g4b6c8d0e2f4`             |
| `healthtech_data_profile`          | `g4b6c8d0e2f4`             |
| `project_healthtech_classification`| `g4b6c8d0e2f4`             |
| `fintech_data_profile`             | `g4b6c8d0e2f4`             |
| `project_fintech_classification`   | `g4b6c8d0e2f4`             |
| `project_healthtech_gap_analysis`  | `j7e9f1a3b5c7`             |
| `project_fintech_gap_analysis`     | `k8f0g2b4c6d8`             |
| `project_certification_obligations` | `q4d6f8a0b2c4`             |
| `project_certification_estimations`| `q4d6f8a0b2c4`             |

GARANTIE "AUCUNE DONNEE PERDUE" — demandé explicitement le 26/09/2026 :

Cette migration ne fait QUE des `CREATE TABLE`. Aucune de ses 17 tables
n'existe dans la base au moment de l'appliquer (vérifié sur
`information_schema` le 26/09/2026), donc aucune donnée ne peut être
écrasée. Aucune table déjà présente n'est touchée : ni `DROP`, ni `ALTER`,
ni `TRUNCATE`. En particulier `project_copilot_conversations`, qui existe
et contient potentiellement des conversations, n'est pas concernée (elle
serait recréée par `m9a1b3c5d7e9` si on rejouait cette migration).

Reste à faire SÉPARÉMENT, non inclus ici volontairement (ce sont des
ALTER sur des tables existantes) :

1. `content_embeddings` : CheckConstraint `ck_content_embeddings_domaine`
   à élargir de 11 à 16 valeurs. En base aujourd'hui : dbe,
   annonce_legale, statuts, pre_depot, rejet, tarifs, pacte_fondateurs,
   roadmap, forme_juridique, statuts_societe, assurance_sectorielle.
   Manquantes : `rgpd`, `ai_act`, `secteur_fintech`, `secteur_healthtech`,
   `certification_secnumcloud`. Sans ça les agents RGPD / AI Act /
   secnumcloud lèvent une violation de CHECK dès qu'ils cherchent dans le
   corpus.
2. `legal_texts.type_source` : colonne absente en base alors que le modèle
   la déclare NOT NULL. Tout SELECT sur `legal_texts` échoue.

Les deux sont des opérations de CATALOGUE uniquement (ALTER TABLE DROP /
ADD CONSTRAINT, ADD COLUMN avec défaut non volatil sur PostgreSQL 11+,
ici 17.6) : elles ne réécrivent pas la table et ne perdent aucune ligne.
Elles sont traitées dans une migration séparée pour que le choix soit
explicite.

NOTE DE DRIFT préexistante, hors périmètre : le modèle
`backend/shared/knowledge_base/models/content_embeddings.py:91-96` déclare 15
domaines (sans `certification_secnumcloud`) alors que la migration
`q4d6f8a0b2c4` en déclare 16 et que
`agents/compliance_agent/secnumcloud_service.py:62` utilise
`'certification_secnumcloud'` à l'exécution. Le modèle est en retard sur la
migration — à corriger séparément, sinon `alembic revision --autogenerate`
signale une divergence permanente.

Revision ID: b1c2d3e4f5a6
Revises: e9f0a1b2c3d4
Create Date: 2026-09-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b1c2d3e4f5a6'
down_revision: Union[str, Sequence[str], None] = 'e9f0a1b2c3d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema — 17 CREATE TABLE, aucun ALTER sur table existante."""

    def uuid_pk() -> sa.Column:
        return sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False,
                         server_default=sa.text('gen_random_uuid()'))

    def project_fk(name: str) -> sa.ForeignKeyConstraint:
        return sa.ForeignKeyConstraint(['project_id'], ['projects.id'],
                                       name=name, ondelete='CASCADE')

    def timestamps() -> list[sa.Column]:
        return [
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text('now()')),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text('now()')),
        ]

    # =====================================================================
    # RGPD / AIPD (service 3.3.1 / 3.3.4) — e5f6a7b8c9d0 + f1a2b3c4d5e6
    # =====================================================================
    op.create_table(
        'compliance_data_profile',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('collecte_donnees_sensibles', sa.Boolean(), nullable=True),
        sa.Column('collecte_donnees_mineurs', sa.Boolean(), nullable=True),
        sa.Column('profilage', sa.Boolean(), nullable=True),
        sa.Column('partage_avec_tiers', sa.Boolean(), nullable=True),
        sa.Column('transfert_hors_ue', sa.Boolean(), nullable=True),
        *timestamps(),
        project_fk('compliance_data_profile_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_compliance_data_profile_project_id'),
    )
    op.create_table(
        'project_rgpd_obligations',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('nom', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('statut', sa.String(20), nullable=False, server_default='a_faire'),
        sa.Column('legal_text_id', postgresql.UUID(as_uuid=True), nullable=True),
        # Etat final : ajoute par f1a2b3c4d5e6, absent si on rejouait
        # e5f6a7b8c9d0 seul -> le modele le declare NOT NULL.
        sa.Column('lie_a_aipd', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        *timestamps(),
        project_fk('project_rgpd_obligations_project_id_fkey'),
        sa.ForeignKeyConstraint(['legal_text_id'], ['legal_texts.id'],
                                name='project_rgpd_obligations_legal_text_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'nom', name='uq_project_rgpd_obligations_project_nom'),
        sa.CheckConstraint("statut IN ('a_faire', 'fait')", name='ck_project_rgpd_obligations_statut'),
    )
    op.create_table(
        'project_rgpd_obligations_history',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('nom', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('statut', sa.String(20), nullable=False),
        sa.Column('lie_a_aipd', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        project_fk('project_rgpd_obligations_history_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("statut IN ('a_faire', 'fait')",
                           name='ck_project_rgpd_obligations_history_statut'),
    )
    # aipd_analyses référence project_rgpd_obligations -> cree apres.
    op.create_table(
        'aipd_analyses',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('project_rgpd_obligation_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('contenu', sa.Text(), nullable=False),
        sa.Column('generated_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        project_fk('aipd_analyses_project_id_fkey'),
        sa.ForeignKeyConstraint(['project_rgpd_obligation_id'],
                                ['project_rgpd_obligations.id'],
                                name='aipd_analyses_project_rgpd_obligation_id_fkey',
                                ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )

    # =====================================================================
    # AI Act (service 3.3.12) — f3a5b7c9d1e2
    # =====================================================================
    op.create_table(
        'ai_act_data_profile',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('utilise_ia', sa.Boolean(), nullable=True),
        sa.Column('usage_biometrie_ou_identification', sa.Boolean(), nullable=True),
        sa.Column('usage_scoring_emploi_credit_ou_education', sa.Boolean(), nullable=True),
        sa.Column('usage_infrastructure_ou_securite_critique', sa.Boolean(), nullable=True),
        sa.Column('interagit_ou_genere_contenu_pour_utilisateurs', sa.Boolean(), nullable=True),
        sa.Column('developpe_modele_ia_usage_general', sa.Boolean(), nullable=True),
        *timestamps(),
        project_fk('ai_act_data_profile_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_ai_act_data_profile_project_id'),
    )
    op.create_table(
        'project_ai_act_classification',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('categorie_risque', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        *timestamps(),
        project_fk('project_ai_act_classification_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_project_ai_act_classification_project_id'),
        sa.CheckConstraint(
            "categorie_risque IN ('interdit', 'haut_risque', 'risque_limite', 'gouvernance_gpai', 'minimal')",
            name='ck_project_ai_act_classification_categorie_risque',
        ),
    )
    op.create_table(
        'project_ai_act_obligations',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('nom', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('statut', sa.String(20), nullable=False, server_default='a_faire'),
        sa.Column('legal_text_id', postgresql.UUID(as_uuid=True), nullable=True),
        *timestamps(),
        project_fk('project_ai_act_obligations_project_id_fkey'),
        sa.ForeignKeyConstraint(['legal_text_id'], ['legal_texts.id'],
                                name='project_ai_act_obligations_legal_text_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'nom', name='uq_project_ai_act_obligations_project_nom'),
        sa.CheckConstraint("statut IN ('a_faire', 'fait')",
                           name='ck_project_ai_act_obligations_statut'),
    )
    # Archive figee : pas de FK sur project_id (etat final d'origine).
    op.create_table(
        'project_ai_act_obligations_history',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('nom', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('statut', sa.String(20), nullable=False),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("statut IN ('a_faire', 'fait')",
                           name='ck_project_ai_act_obligations_history_statut'),
    )

    # =====================================================================
    # Detection sectorielle (service 3.3.5) — g4b6c8d0e2f4
    # =====================================================================
    op.create_table(
        'project_sector_detection',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('secteur_detecte', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        *timestamps(),
        project_fk('project_sector_detection_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_project_sector_detection_project_id'),
        sa.CheckConstraint("secteur_detecte IN ('healthtech', 'fintech', 'aucun')",
                           name='ck_project_sector_detection_secteur_detecte'),
    )
    op.create_table(
        'healthtech_data_profile',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('est_dispositif_medical', sa.Boolean(), nullable=True),
        sa.Column('fournit_aide_decision_diagnostique_ou_therapeutique', sa.Boolean(), nullable=True),
        sa.Column('risque_deces_ou_deterioration_irreversible', sa.Boolean(), nullable=True),
        sa.Column('risque_intervention_chirurgicale_ou_deterioration_grave', sa.Boolean(), nullable=True),
        *timestamps(),
        project_fk('healthtech_data_profile_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_healthtech_data_profile_project_id'),
    )
    op.create_table(
        'project_healthtech_classification',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('classe_risque', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        *timestamps(),
        project_fk('project_healthtech_classification_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_project_healthtech_classification_project_id'),
        sa.CheckConstraint(
            "classe_risque IN ('non_dispositif_medical', 'I', 'IIa', 'IIb', 'III')",
            name='ck_project_healthtech_classification_classe_risque',
        ),
    )
    op.create_table(
        'fintech_data_profile',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('gere_fonds_ou_paiements_clients', sa.Boolean(), nullable=True),
        sa.Column('volume_mensuel_depasse_3_millions', sa.Boolean(), nullable=True),
        sa.Column('propose_transmission_de_fonds', sa.Boolean(), nullable=True),
        sa.Column('gere_investissement_ou_actifs', sa.Boolean(), nullable=True),
        *timestamps(),
        project_fk('fintech_data_profile_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_fintech_data_profile_project_id'),
    )
    op.create_table(
        'project_fintech_classification',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('type_agrement', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        *timestamps(),
        project_fk('project_fintech_classification_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_project_fintech_classification_project_id'),
        sa.CheckConstraint(
            "type_agrement IN ('aucun', 'agrement_simplifie', 'agrement_classique')",
            name='ck_project_fintech_classification_type_agrement',
        ),
    )

    # =====================================================================
    # Gap analysis — j7e9f1a3b5c7 / k8f0g2b4c6d8
    # (c1a2b3c4d5e6 les recree a l'identique apres les avoir supprimees :
    #  DDL identique, donc une seule creation suffit ici)
    # =====================================================================
    op.create_table(
        'project_healthtech_gap_analysis',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('chapitre', sa.Text(), nullable=False),
        sa.Column('obligations', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('justification', sa.Text(), nullable=False),
        *timestamps(),
        project_fk('project_healthtech_gap_analysis_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'chapitre',
                            name='uq_project_healthtech_gap_analysis_project_chapitre'),
        sa.CheckConstraint(
            "chapitre IN ('obligations_fabricant', 'evaluation_clinique', "
            "'surveillance_post_commercialisation')",
            name='ck_project_healthtech_gap_analysis_chapitre',
        ),
    )
    op.create_table(
        'project_fintech_gap_analysis',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('obligations', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('justification', sa.Text(), nullable=False),
        *timestamps(),
        project_fk('project_fintech_gap_analysis_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id',
                            name='uq_project_fintech_gap_analysis_project_id'),
    )

    # =====================================================================
    # Certification SecNumCloud (service 3.3.11) — q4d6f8a0b2c4
    # =====================================================================
    _TYPE_CERTIFICATION_CHECK = "type_certification IN ('secnumcloud')"
    op.create_table(
        'project_certification_obligations',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('type_certification', sa.String(20), nullable=False),
        sa.Column('nom', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('ordre', sa.Integer(), nullable=False),
        sa.Column('statut', sa.String(20), nullable=False, server_default='a_faire'),
        sa.Column('legal_text_id', postgresql.UUID(as_uuid=True), nullable=True),
        *timestamps(),
        project_fk('project_certification_obligations_project_id_fkey'),
        sa.ForeignKeyConstraint(['legal_text_id'], ['legal_texts.id'],
                                name='project_certification_obligations_legal_text_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'type_certification', 'nom',
                            name='uq_project_certification_obligations_project_type_nom'),
        sa.CheckConstraint(_TYPE_CERTIFICATION_CHECK,
                           name='ck_project_certification_obligations_type'),
        sa.CheckConstraint("statut IN ('a_faire', 'fait')",
                           name='ck_project_certification_obligations_statut'),
    )
    op.create_table(
        'project_certification_estimations',
        uuid_pk(),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('type_certification', sa.String(20), nullable=False),
        sa.Column('delai_mois_min', sa.Integer(), nullable=False),
        sa.Column('delai_mois_max', sa.Integer(), nullable=False),
        sa.Column('cout_estime_min', sa.Integer(), nullable=False),
        sa.Column('cout_estime_max', sa.Integer(), nullable=False),
        sa.Column('justification', sa.Text(), nullable=False),
        sa.Column('generated_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        project_fk('project_certification_estimations_project_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'type_certification',
                            name='uq_project_certification_estimations_project_type'),
        sa.CheckConstraint(_TYPE_CERTIFICATION_CHECK,
                           name='ck_project_certification_estimations_type'),
    )


def downgrade() -> None:
    """Downgrade schema — sens inverse strict, aucune donnée existante touchée."""
    op.drop_table('project_certification_estimations')
    op.drop_table('project_certification_obligations')
    op.drop_table('project_fintech_gap_analysis')
    op.drop_table('project_healthtech_gap_analysis')
    op.drop_table('project_fintech_classification')
    op.drop_table('fintech_data_profile')
    op.drop_table('project_healthtech_classification')
    op.drop_table('healthtech_data_profile')
    op.drop_table('project_sector_detection')
    op.drop_table('project_ai_act_obligations_history')
    op.drop_table('project_ai_act_obligations')
    op.drop_table('project_ai_act_classification')
    op.drop_table('ai_act_data_profile')
    op.drop_table('aipd_analyses')
    op.drop_table('project_rgpd_obligations_history')
    op.drop_table('project_rgpd_obligations')
    op.drop_table('compliance_data_profile')
