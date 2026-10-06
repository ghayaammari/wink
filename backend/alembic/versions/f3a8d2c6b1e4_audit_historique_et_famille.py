"""document_audits : un rapport par clic (historique) ; anomalies : famille, cibles, valeur vivante

Étape 2 de `claude/document-audit-agent-implementation.md` (§2.1 et §2.2).

## `document_audits` : retirer `uq_document_audits_version`

Règle 1-P.3 de la spec : *chaque clic sur « Analyser » crée un nouveau rapport,
l'historique reste consultable, aucun rapport n'est jamais écrasé.* La contrainte
`UNIQUE (document_version_id)` imposait l'inverse (un seul rapport par version,
l'ancien supprimé à chaque relance).

L'index non unique `ix_document_audits_document_version_id` existe déjà : la
recherche du dernier rapport d'une version reste indexée.

## `document_audit_anomalies` : 3 colonnes

| Colonne | Rôle |
|---|---|
| `famille` (`INT`/`OBS`/`LEG`) | À quelle question l'anomalie répond. NOT NULL, sans défaut : un défaut rangerait en silence toute anomalie oubliée dans la même famille. |
| `cibles_additionnelles` (JSONB) | Blocs en conflit en plus de `cible` (INT-3 : toujours au moins deux cibles). |
| `valeur_vivante` (TEXT) | Valeur actuelle du profil, séparée de `valeur_actuelle` (OBS : « imprimé : Paris / actuellement : Lyon »). |

## Rattrapage des lignes existantes

Des anomalies produites avant cette migration n'ont pas de `famille`. Elles sont
rattachées d'après le tool qui les a produites (`code_controle`), selon la même
classification que `agents/document_audit_agent/tools/` :

- `C-06` (dirigeants) : OBS ;
- `C-05` (associés) : OBS, sauf `repartition_non_renseignee` et
  `repartition_totale_incoherente` (INT) ;
- `C-04` (identité) : OBS, sauf `*_non_renseignee` (INT) ;
- `C-03` (capital) : OBS pour `capital_divergent` et `capital_figee_illisible`, INT sinon ;
- tout le reste (`C-02`, `C-07`, `C-08`, …) : INT.

## Le `downgrade` peut échouer sur des données réelles

Remettre `UNIQUE (document_version_id)` est refusé dès qu'une version a plus
d'un rapport — c'est le but de cette migration. Pour revenir en arrière, il faut
d'abord ne garder qu'un rapport par version.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f3a8d2c6b1e4"
down_revision = "c3e7a91b4d25"
branch_labels = None
depends_on = None

CK_FAMILLE = "ck_doc_audit_anon_famille"


def upgrade() -> None:
    # --- document_audits : plus d'unicité par version ---------------------
    op.drop_constraint("uq_document_audits_version", "document_audits", type_="unique")

    # --- document_audit_anomalies ----------------------------------------
    op.add_column("document_audit_anomalies", sa.Column("famille", sa.String(3), nullable=True))
    op.add_column(
        "document_audit_anomalies",
        sa.Column("cibles_additionnelles", postgresql.JSONB(), nullable=True),
    )
    op.add_column("document_audit_anomalies", sa.Column("valeur_vivante", sa.Text(), nullable=True))

    # Rattrapage des lignes existantes (voir la docstring), avant le NOT NULL.
    op.execute(
        sa.text(
            """
            UPDATE document_audit_anomalies SET famille = CASE
              WHEN code_controle = 'C-06' THEN 'OBS'
              WHEN code_controle = 'C-05'
                   AND code NOT IN ('repartition_non_renseignee',
                                    'repartition_totale_incoherente') THEN 'OBS'
              WHEN code_controle = 'C-04' AND code !~ '_non_renseignee$' THEN 'OBS'
              WHEN code_controle = 'C-03'
                   AND code IN ('capital_divergent', 'capital_figee_illisible') THEN 'OBS'
              ELSE 'INT'
            END
            """
        )
    )

    op.alter_column("document_audit_anomalies", "famille", nullable=False)
    op.create_check_constraint(
        CK_FAMILLE, "document_audit_anomalies", "famille IN ('INT','OBS','LEG')"
    )


def downgrade() -> None:
    op.drop_constraint(CK_FAMILLE, "document_audit_anomalies", type_="check")
    op.drop_column("document_audit_anomalies", "valeur_vivante")
    op.drop_column("document_audit_anomalies", "cibles_additionnelles")
    op.drop_column("document_audit_anomalies", "famille")
    op.create_unique_constraint(
        "uq_document_audits_version", "document_audits", ["document_version_id"]
    )
