"""ajoute roadmap_nodes.preuve_requise et preuve_attendue

Revision ID: e4a8c2f6b1d9
Revises: b3f7d1a9c5e2
Create Date: 2026-10-06 12:00:00.000000

Seules certaines étapes de la roadmap appellent un justificatif (récépissé,
Kbis, attestation...). `preuve_requise` pilote l'affichage du bouton d'upload,
`preuve_attendue` dit quoi déposer. Défaut `false` : les lignes existantes
n'affichent plus d'upload tant que le seed ne les a pas renseignées.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e4a8c2f6b1d9'
down_revision: Union[str, Sequence[str], None] = 'b3f7d1a9c5e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'roadmap_nodes',
        sa.Column('preuve_requise', sa.Boolean(), nullable=False, server_default=sa.text('false')),
    )
    op.add_column('roadmap_nodes', sa.Column('preuve_attendue', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('roadmap_nodes', 'preuve_attendue')
    op.drop_column('roadmap_nodes', 'preuve_requise')
