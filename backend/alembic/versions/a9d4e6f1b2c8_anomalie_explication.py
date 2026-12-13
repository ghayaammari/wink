"""ajoute `explication` à `document_audit_anomalies` (spec 4.B)

## Pourquoi

Le tool d'explication (4.B) ajoute un complément pédagogique — « pourquoi c'est un
problème » — à une anomalie déterministe. Il n'écrit JAMAIS dans `message` : les faits
(valeurs, articles) restent ceux du code. Un champ dédié, plutôt que `notes`, pour que le
front sache ce qu'il affiche et l'encadre à part.

## Compatibilité

Colonne `Text` nullable, sans valeur par défaut : les anciennes lignes restent valides
(`NULL` = pas d'explication). Aucune réécriture de table.

## `downgrade`

Supprime la colonne : les explications sont régénérables (cache), le fait ne l'est pas, et
il n'est pas dans cette colonne.
"""
import sqlalchemy as sa
from alembic import op

revision = "a9d4e6f1b2c8"
down_revision = "f8c2d5a7b913"
branch_labels = None
depends_on = None

TABLE = "document_audit_anomalies"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("explication", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column(TABLE, "explication")
