"""élargit `cible_libelle` et `message_court` de `document_audit_anomalies` (255 -> Text)

## Le problème

Le libellé d'une cible porte maintenant « Article N › clause (page N) », avec les titres
tels qu'imprimés dans le document. Un titre long suffit à dépasser 255 caractères ; Postgres
refuse alors la ligne (`StringDataRightTruncation`) et, comme tout le rapport s'écrit dans
une seule transaction, l'audit entier passe en échec avec zéro anomalie.
`message_court` (8 mots) est concerné aussi : le contrôle C-11 y remplace un marqueur par
un titre imprimé, de longueur libre.

## Le correctif

`String(255)` -> `Text`. Sur PostgreSQL, passer de `varchar(n)` à `text` ne réécrit pas la
table et ne perd rien.

## `downgrade`

Revenir à `varchar(255)` échoue volontairement si une ligne dépasse 255 caractères : tronquer
en silence perdrait un emplacement que l'utilisateur lit. Dans ce cas, raccourcir ou vider les
lignes concernées avant de redescendre.
"""
import sqlalchemy as sa
from alembic import op

revision = "f8c2d5a7b913"
down_revision = "e7a3b5d9c102"
branch_labels = None
depends_on = None

TABLE = "document_audit_anomalies"


def upgrade() -> None:
    op.alter_column(TABLE, "cible_libelle", existing_type=sa.String(255),
                    type_=sa.Text(), existing_nullable=True)
    op.alter_column(TABLE, "message_court", existing_type=sa.String(255),
                    type_=sa.Text(), existing_nullable=False)


def downgrade() -> None:
    op.alter_column(TABLE, "message_court", existing_type=sa.Text(),
                    type_=sa.String(255), existing_nullable=False)
    op.alter_column(TABLE, "cible_libelle", existing_type=sa.Text(),
                    type_=sa.String(255), existing_nullable=True)
