"""widen researcher_field_values.source and validation_status columns

Un stub `c3874844861f` (08/09/2026) avait déjà identifié ce besoin mais son
upgrade()/downgrade() étaient vides (jamais complété, jamais appliqué —
`alembic current` au 22/09/2026 confirme un seul head, `c1a2b3c4d5e6`, qui ne
passe pas par ce stub). Cette migration-ci part directement de la tête
réelle et corrige pour de vrai.

Bug constaté en conditions réelles le 22/09/2026 : une première extraction
HAL/OpenAlex sur un compte de test a échoué sur CHAQUE travail avec
`StringDataRightTruncation: value too long for type character varying(20)`
— `source='extracted_from_papers'` fait 21 caractères, un caractère de plus
que la colonne VARCHAR(20) d'origine. `validation_status` n'a pas le même
bug aujourd'hui (`'pending_confirmation'` fait exactement 20 caractères,
tient pile) mais est élargie par précaution en même temps, sans marge
sinon au moindre statut plus long ajouté au CHECK plus tard.

Deuxième correction, le 26/09/2026 — l'id de cette migration a changé.

Elle était initialement écrite avec `revision = 'd2e3f4a5b6c7'`, un id
déjà utilisé par `d2e3f4a5b6c7_extend_documents_document_type.py`
(down_revision `f7b1c2d3e4f6`). Deux fichiers pour un id = Alembic n'indexe
plus qu'une révision par id (`UserWarning: Revision d2e3f4a5b6c7 is present
more than once`) et le graphe devient ambigu : `alembic heads` renvoie 3 têtes
et `alembic upgrade head` échoue en `Multiple head revisions are present`.
Conséquence concrète : cette migration n'a jamais pu être appliquée, et
l'extraction HAL/OpenAlex échouait toujours sur `StringDataRightTruncation`
(colonne `source` restée en VARCHAR(20) en base).

L'id est donc passé à `a4b5c6d7e8f9`, jamais appliqué nulle part puisque la
migration n'a jamais pu tourner — renommer un id de migration non appliquée
n'est donc pas cassant.

`down_revision` passe aussi de `c1a2b3c4d5e6` à `f6b7c8d9e0f1` : c'est le
head réellement en base (`alembic current` au 26/09/2026), qui descend
déjà de `c1a2b3c4d5e6`. Greffée sur le head appliqué, cette migration est
la seule restante à jouer sur cette base, et reste jouable avec
`alembic upgrade a4b5c6d7e8f9` — `head` échouerait, la branche
`d67ee243613c` (research_need_matches, non appliquée) étant un autre head.

Revision ID: a4b5c6d7e8f9
Revises: f6b7c8d9e0f1
Create Date: 2026-09-22 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a4b5c6d7e8f9'
down_revision: Union[str, Sequence[str], None] = 'f6b7c8d9e0f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        'researcher_field_values', 'source',
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
    )
    op.alter_column(
        'researcher_field_values', 'validation_status',
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
        existing_server_default=sa.text("'pending_confirmation'::character varying"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column(
        'researcher_field_values', 'validation_status',
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
        existing_server_default=sa.text("'pending_confirmation'::character varying"),
    )
    op.alter_column(
        'researcher_field_values', 'source',
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
