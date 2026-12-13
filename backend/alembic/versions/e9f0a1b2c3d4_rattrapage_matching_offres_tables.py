"""rattrapage: tables du matching/offres absentes de la base de dev

Contexte (constaté le 26/09/2026 sur `GET /investisseur/offres`) :
`alembic/versions/` porte 3 têtes non fusionnées, et la base n'en a qu'une
appliquée :

- `a4b5c6d7e8f9` — la lignée de cette base (documents, annonces légales,
  copilot, knowledge base...)
- `d67ee243613c` — Matching / offres (EPIC-06 + EPIC-07) : jamais appliquée
- `c1a2b3c4d5e6` — RGPD/AIPD, AI Act, sector, gap analysis, pitch,
  certification, `research_needs` : jamais appliquée

Aucune des deux dernières n'est jouable telle quelle :

- `alembic upgrade d67ee243613c` échoue en `RangeNotAncestorError` (la tête
  courante n'est pas son ancêtre), il faudrait d'abord un `merge heads` ;
- un `upgrade heads` complet rejouerait 20 migrations et buterait sur
  `m9a1b3c5d7e9`, qui recrée `project_copilot_conversations` -- table
  pourtant déjà présente en base (créée hors chaîne Alembic) ;
- l'ordre topologique n'est pas garanti entre les deux branches :
  `research_need_matches` (FK vers `research_needs`) pourrait être créée
  avant `research_needs`.

Cette migration crée donc, sur la lignée réellement appliquée, les 6 tables
dont le code a besoin pour le matching Startup <-> Investisseur et
Startup <-> Chercheur. Le DDL est repris tel quel des migrations d'origine,
dans leur état final (donc `administrative_guides` est créée directement avec
les 5 domaines de `b7c8d9e0f1a2`, pas les 2 de `f6a7b8c9d0e1`) :

| table                     | migration d'origine                     |
|---------------------------|-----------------------------------------|
| `research_needs`          | `c1a2b3c4d5e6` (section 3)              |
| `research_need_matches`   | `e3f4a5b6c7d8`                          |
| `administrative_guides`   | `f6a7b8c9d0e1` + `b7c8d9e0f1a2`        |
| `investment_offers`       | `364b5606ee42`                          |
| `investment_offer_matches`| `364b5606ee42`                          |
| `project_offer_matches`   | `d67ee243613c`                          |

Les tables hors matching de la branche `c1a2b3c4d5e6` (RGPD, AI Act, sector,
gap analysis, pitch, certification) ne sont PAS créees ici : sans elles, les
pages correspondantes continueront de renvoyer 500. Les réparer suppose le
merge des 3 têtes -- voir la note "Limite connue" plus bas.

Limite connue : les migrations d'origine restent non appliquées. Un jour, un
`alembic merge heads` suivi de `alembic upgrade heads` échouera sur ces 6
tables (`relation ... already exists`) : il faudra alors rendre
`364b5606ee42`, `d67ee243613c`, `e3f4a5b6c7d8`, `f6a7b8c9d0e1`,
`b7c8d9e0f1a2` et `c1a2b3c4d5e6` idempotents (`checkfirst=True` sur leurs
`create_table`). Cette migration est donc un pansement sur une base de dev,
pas la résolution du problème de fond : 3 têtes non fusionnées.

Revision ID: e9f0a1b2c3d4
Revises: a4b5c6d7e8f9
Create Date: 2026-09-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e9f0a1b2c3d4'
down_revision: Union[str, Sequence[str], None] = 'a4b5c6d7e8f9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # research_needs avant research_need_matches : FK.
    op.create_table(
        'research_needs',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('type_besoin', sa.String(20), nullable=False),
        sa.Column('titre', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('statut', sa.String(20), server_default='ouvert', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("type_besoin IN ('probleme', 'expertise')", name='ck_research_needs_type_besoin'),
        sa.CheckConstraint("statut IN ('ouvert', 'ferme')", name='ck_research_needs_statut'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='research_needs_project_id_fkey', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='research_needs_pkey'),
    )
    op.create_table(
        'research_need_matches',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('research_need_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('matches', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('synthese', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['research_need_id'], ['research_needs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('research_need_id', name='uq_research_need_matches_research_need_id'),
    )

    # Etat final de f6a7b8c9d0e1 + b7c8d9e0f1a2 : les 5 domaines d'un coup.
    op.create_table(
        'administrative_guides',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('domaine', sa.String(length=50), nullable=False),
        sa.Column('source_nom', sa.String(length=150), nullable=False),
        sa.Column('source_url', sa.Text(), nullable=False),
        sa.Column('titre', sa.String(length=255), nullable=True),
        sa.Column('texte_brut', sa.Text(), nullable=False),
        sa.Column('chunking_suggere', sa.String(length=20), server_default='par_paragraphe', nullable=False),
        sa.Column('statut_contenu', sa.String(length=20), server_default='extrait_automatique', nullable=False),
        sa.Column('collecte_le', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('domaine', 'source_url', name='uq_administrative_guides_domaine_url'),
        sa.CheckConstraint(
            "statut_contenu IN ('extrait_automatique', 'valide_humain')",
            name='ck_administrative_guides_statut_contenu',
        ),
        sa.CheckConstraint(
            "domaine IN ('pacte_fondateurs', 'pre_depot', 'statuts', 'tarifs', 'annonce_legale')",
            name='ck_administrative_guides_domaine',
        ),
    )

    # investment_offers avant investment_offer_matches : FK.
    op.create_table(
        'investment_offers',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('investor_profile_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('titre', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('montant_propose', sa.Integer(), nullable=False),
        sa.Column('secteurs_cibles', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('stades_cibles', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('statut', sa.String(length=20), server_default='ouvert', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['investor_profile_id'], ['investor_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('montant_propose > 0', name='ck_investment_offers_montant_propose_positif'),
        sa.CheckConstraint("statut IN ('ouvert', 'ferme')", name='ck_investment_offers_statut'),
    )
    op.create_table(
        'investment_offer_matches',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('investment_offer_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('matches', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('synthese', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['investment_offer_id'], ['investment_offers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('investment_offer_id', name='uq_investment_offer_matches_offer_id'),
    )
    op.create_table(
        'project_offer_matches',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('matches', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('synthese', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', name='uq_project_offer_matches_project_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('project_offer_matches')
    op.drop_table('investment_offer_matches')
    op.drop_table('investment_offers')
    op.drop_table('administrative_guides')
    op.drop_table('research_need_matches')
    op.drop_table('research_needs')
