"""ajoute la progression à `document_audits` (service 1.1.17, progression de l'analyse)

## Pourquoi

Pendant qu'une analyse tourne, l'écran doit dire où elle en est : quelle étape, combien
de lots examinés, si le service est en pause faute de quota. Cet état vit côté serveur
pour survivre à un changement de page.

- `etapes` (JSONB) : `[{code, libelle, statut, fait, total, nb_anomalies, debut, fin}]`.
  Même choix que `perimetre` et `compteurs` : lu et écrit avec le rapport, jamais
  interrogé étape par étape.
- `mis_a_jour_le` : « signe de vie » écrit à chaque étape/lot terminé. Permet de
  distinguer une analyse lente d'une analyse morte, sans attendre un délai global.
- `en_pause_jusqua` : renseigné quand toutes les clés du modèle sont en pause.

## Compatibilité

`etapes` a une valeur par défaut (`[]`), les deux dates sont nullables : les anciens
rapports restent valides, sans étapes détaillées (le code lit `[]` comme « pas de
progression connue »). Aucune réécriture de ligne.

## `downgrade`

Supprime les trois colonnes : la progression est un état transitoire, rien de
définitif n'y est stocké.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b3f7d1a9c5e2"
down_revision = "a9d4e6f1b2c8"
branch_labels = None
depends_on = None

TABLE = "document_audits"


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column(
            "etapes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(TABLE, sa.Column("mis_a_jour_le", sa.DateTime(timezone=True), nullable=True))
    op.add_column(TABLE, sa.Column("en_pause_jusqua", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column(TABLE, "en_pause_jusqua")
    op.drop_column(TABLE, "mis_a_jour_le")
    op.drop_column(TABLE, "etapes")
