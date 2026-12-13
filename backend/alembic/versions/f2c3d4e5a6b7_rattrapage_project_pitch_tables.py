"""rattrapage: project_pitch_profiles / project_pitch_decks absents

Dernier `UndefinedTable` de la session du 26-27/09/2026 : la page
/entrepreneur/pitch-deck renvoie 500 sur ses deux endpoints
(GET /projects/{id}/pitch       -> project_pitch_decks,
 GET /projects/{id}/pitch/profile -> project_pitch_profiles).

Les 2 tables sont creees par `n1b3c5d7e9f1_add_project_pitch_tables.py`,
sur la branche `c1a2b3c4d5e6` — celle des 15 revisions jamais jouees sur
cette base. Meme cause que les 3 migrations de rattrapage precedentes
(a4b5c6d7e8f9, b1c2d3e4f5a6, e9f0a1b2c3d4) : la base n'a suivi qu'une
seule des 3 tetes du depot.

DDL repris TEL QUEL de n1b3c5d7e9f1. Verifie que c'est la SEULE migration
du depot qui touche `project_pitch_*` (grep sur alembic/versions) : aucun
ALTER, aucun index, aucune colonne ajoutee ulterieurement sur ces 2 tables,
donc ce DDL est definitif et il n'y a rien d'autre a rejouer. Ancien pour
la DDL identique : `c1a2b3c4d5e6` recree ces tables a l'identique apres
les avoir supprimees, ce qui ne change rien a l'etat final.

AUCUNE DONNEE PERDUE — exigence explicite de l'utilisateur pour toute la
session : cette migration ne fait QUE 2 CREATE TABLE. Aucune table
existante n'est touchee (ni DROP, ni ALTER, ni TRUNCATE), et les 2 tables
ciblees sont verifiees ABSENTES de la base avant application, donc aucune
donnee ne peut etre ecrasee.

Apres application :
  select count(*) from information_schema.tables
   where table_schema='public'
     and table_name in ('project_pitch_profiles','project_pitch_decks');

Les 2 tables sont des contenues VIDEES par construction (service 6.6.2,
generateur de pitch deck) : le profil se remplit depuis l'UI
(pitch_profile_service.get_or_create_profile cree la ligne a la volee), le
deck est genere par le copilot. Aucune donnee existante a migrer.

Revision ID: f2c3d4e5a6b7
Revises: d4e5f6a7b8c9
Create Date: 2026-09-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'f2c3d4e5a6b7'
down_revision: Union[str, Sequence[str], None] = 'd4e5f6a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema — 2 CREATE TABLE, aucun ALTER sur table existante."""
    op.create_table(
        'project_pitch_profiles',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False,
                  server_default=sa.text('gen_random_uuid()')),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('probleme', sa.Text(), nullable=True),
        sa.Column('solution', sa.Text(), nullable=True),
        sa.Column('marche', sa.Text(), nullable=True),
        sa.Column('modele_economique', sa.Text(), nullable=True),
        sa.Column('concurrence', sa.Text(), nullable=True),
        sa.Column('traction', sa.Text(), nullable=True),
        sa.Column('financements', sa.Text(), nullable=True),
        sa.Column('roadmap', sa.Text(), nullable=True),
        sa.Column('demande_investissement', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id'),
    )
    op.create_table(
        'project_pitch_decks',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False,
                  server_default=sa.text('gen_random_uuid()')),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('generated_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('project_pitch_decks')
    op.drop_table('project_pitch_profiles')
