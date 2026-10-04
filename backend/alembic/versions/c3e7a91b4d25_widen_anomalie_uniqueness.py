"""corrige uq_doc_audit_anon : la cible seule n'identifie pas un constat

Découvert en phase 3, sur les 16 documents réels du coffre-fort.

## Ce que la contrainte faisait

`document_audit_anomalies` portait `UNIQUE (audit_id, code, cible)`. Sa raison
d'être, inscrite dans la docstring du modèle, était d'empêcher qu'un contrôle
qui tourne deux fois sur le même bloc n'inflate les compteurs.

Pour un constat **ancré sur une section**, le triplet suffit : un code, une
section. `capital_non_renseigne` sur `titre_article_7`, ça n'existe qu'une fois.

## Ce qu'elle empêchait

Les constats **ancrés sur une page ou sur le document** n'ont pas de section :
ils visent une zone (`equipe_capital`, `informations_legales`, ...). Deux champs
manquants différents sur la même zone partagent donc le même `code` et la même
`cible`.

Mesuré : le PDF d'un statuts imprime 14 placeholders différents — `(siège social
non renseigné)`, `(date de naissance non renseignée)`, `(capital non
renseigné)`, ... — et `filet_placeholders` les signale tous avec
`cible = equipe_capital`. La base n'en acceptait **qu'un seul** : le rapport
entier mourait sur une `UniqueViolation`, et l'audit se terminait en `echec`
avec zéro anomalie. Quatorze constats réels perdus, et un rapport qui disait
« rien à signaler » alors que le document en portait quatorze.

Autrement dit : la contrainte ne protégeait pas les compteurs, elle
**supprimait l'audit**.

## Le correctif

`UNIQUE (audit_id, code, cible, champ)`. `champ` porte le nom du champ manquant
— « Siège social » contre « Date de naissance » — et c'est ce qui distingue deux
constats réels qui partagent une cible.

La contrainte garde son rôle : un contrôle qui rejouerait deux fois le même
constat sur le même champ et la même cible échouerait toujours bruyamment.

## Et les colonnes vides

Une première version de cette migration a laissé
`UNIQUE (audit_id, code, cible, champ)` telle quelle. Postgres considère deux
NULL comme **distincts** dans une contrainte d'unicité : deux anomalies sans
cible et sans champ seraient donc passées, et la contrainte aurait cessé de
protéger les compteurs — exactement le rôle qu'elle tient depuis la phase 0.
C'est le test `test_les_contraintes_de_la_base_refusent_une_anomalie_invalide`
qui l'a fait voir, en échouant après la migration.

`NULLS NOT DISTINCT` (PostgreSQL 15+, ici 17.6) ferme le trou sans rien retirer :
un constat dont `cible` ou `champ` est vide reste unique comme un autre, donc un
contrôle qui rejoue deux fois le même constat échoue toujours bruyamment.

## Le `downgrade` échoue volontairement sur des données réelles

Repartir sur `UNIQUE (audit_id, code, cible)` refuse les données qu'un audit de
phase 3 a legitimately produites : deux champs manquants sur la même page
partagent `code` et `cible`. Vérifié sur les 16 documents du coffre-fort — 21
anomalies, dont 2 paires en collision sur l'ancienne clé.

C'est **normal** et c'est la preuve que la contrainte était fausse. Un
`downgrade` ne peut donc pas aboutir sur une base qui contient un audit. Pour y
revenir : vider `document_audit_anomalies` d'abord. C'est le prix d'une
migration qui corrige un modèle, et il vaut mieux l'écrire que le découvrir.
"""
from alembic import op

revision = "c3e7a91b4d25"
down_revision = "b8d4f1c2a903"
branch_labels = None
depends_on = None

CONTRAINTE = "uq_doc_audit_anon"


def upgrade() -> None:
    op.drop_constraint(CONTRAINTE, "document_audit_anomalies", type_="unique")
    op.create_unique_constraint(
        CONTRAINTE,
        "document_audit_anomalies",
        ["audit_id", "code", "cible", "champ"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.drop_constraint(CONTRAINTE, "document_audit_anomalies", type_="unique")
    op.create_unique_constraint(
        CONTRAINTE,
        "document_audit_anomalies",
        ["audit_id", "code", "cible"],
    )
