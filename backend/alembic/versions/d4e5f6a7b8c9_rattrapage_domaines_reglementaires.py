"""rattrapage: legal_texts.type_source + domaines reglementaires(content_embeddings)

Deux manques de la branche `c1a2b3c4d5e6` (jamais appliquee sur cette base),
tous deux bloquants pour la collecte de conformite et le chunking.

1. `legal_texts.type_source` ABSENT de la base alors que le modele le declare
   NOT NULL (backend/shared/knowledge_base/models/legal_texts.py:39, CHECK
   ligne 67-68). Consequence immediate et totale : SQLAlchemy inclut la
   colonne dans tout INSERT ET tout SELECT sur LegalText ->
   - les 6 collecteurs qui ecrivent dans legal_texts (collect_rgpd_articles,
     collect_rgpd_guides, collect_ai_act_articles, collect_mdr_articles,
     collect_secteur_fintech_articles, collect_secnumcloud_guides)
     echouent sur UndefinedColumn ;
   - `chunk_and_embed_legal_texts.py` echoue des sa LECTURE.
   Migration d'origine : `d3a9f21c6b48` (partie 1). Rejouee ici.

2. `ck_content_embeddings_domaine` n'autorise que 11 valeurs, il en faut 16.
   Les 5 ajouts (`rgpd`, `ai_act`, `secteur_fintech`, `secteur_healthtech`,
   `certification_secnumcloud`) correspondent exactement aux domaines
   ecrits par les collecteurs de conformite. Sans eux, tout INSERT
   d'embedding sur ces domaines echoue sur un CheckViolation -- donc meme
   une collecte reussie ne produirait aucun chunk exploitable.
   Migrations d'origine : `d3a9f21c6b48` (rgpd), `e2c4a6b8d0f1` (ai_act),
   `h5c7d9e1f3a5` (secteur_*), `q4d6f8a0b2c4` (certification_secnumcloud).
   Rejouees ici, dans l'etat final de `q4d6f8a0b2c4`.

AUCUNE DONNEE PERDUE, demande explicitement le 26/09/2026 :
- partie 1 : `ADD COLUMN` avec defaut non volatil -> operation de CATALOGUE
  seule sur PostgreSQL 11+ (ici 17.6), pas de reecriture de table, pas de
  LOCK sur les 243 lignes. Les 243 lignes existantes recoivent
  'article_loi', ce qui est exact pour elles (toutes collectees comme
  articles de loi ou guides -> voir legal_texts.type_source).
- partie 2 : `DROP CONSTRAINT` + `ADD CONSTRAINT CHECK` -> exclusivement
  des operations de catalogue, aucun acces aux 1193 lignes. Les 11
  valeurs actuelles restent acceptees : les 6 ajouts sont strictement
  additifs, aucun embedding existant n'est invalide. Si une valeur
  hors-liste existait, `ADD CONSTRAINT` echouerait et la transaction
  serait annulee entierement (transactional DDL) -- rien ne reste a moitie
  applique.

A verifier apres application :
  select type_source, count(*) from legal_texts group by 1;   -- 243 article_loi
  select pg_get_constraintdef(oid) from pg_constraint
    where conrelid='content_embeddings'::regclass and contype='c';

DRIFT PREEXISTANT signale ici, hors perimetre : le modele
`backend/shared/knowledge_base/models/content_embeddings.py:91-96` declare 15
domaines (sans `certification_secnumcloud`) alors que `q4d6f8a0b2c4` en
declare 16 et que `agents/compliance_agent/secnumcloud_service.py:62`
utilise `'certification_secnumcloud'` a l'execution. Cette migration suit
la migration (16), pas le modele (15) : c'est la seule valeur qui rend le
sous-agent SecNumCloud fonctionnel. Le modele est a corriger separement,
sinon `alembic revision --autogenerate` signale une divergence permanente.

Revision ID: d4e5f6a7b8c9
Revises: b1c2d3e4f5a6
Create Date: 2026-09-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, Sequence[str], None] = 'b1c2d3e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TYPE_SOURCE_CHECK = "type_source IN ('article_loi', 'guide_pratique', 'faq', 'pdf')"

# Domaines de content_embeddings dans l'ordre de h5c7d9e1f3a5 puis
# q4d6f8a0b2c4. Listes Python (pas une chaine SQL) pour que chaque valeur
# soit quotee automatiquement : ecrire la chaine a la main sans apostrophes
# produit `CHECK (domaine IN (dbe, ...))` -> 42703 UndefinedColumn "dbe"
# (constate le 26/09/2026 au premier essai de cette migration, rollback
# transactional DDL sans consequence).
_DOMAINES_EMBEDDING = (
    'dbe',
    'annonce_legale',
    'statuts',
    'pre_depot',
    'rejet',
    'tarifs',
    'pacte_fondateurs',
    'roadmap',
    'forme_juridique',
    'statuts_societe',
    'assurance_sectorielle',
    'rgpd',
    'ai_act',
    'secteur_fintech',
    'secteur_healthtech',
    'certification_secnumcloud',
)

_DOMAINES_EMBEDDING_AVANT = _DOMAINES_EMBEDDING[:11]


def _check_domaines(domaines: tuple[str, ...]) -> str:
    return "domaine IN (" + ", ".join(f"'{d}'" for d in domaines) + ")"


def upgrade() -> None:
    """Upgrade schema."""
    # --- 1. legal_texts.type_source (d3a9f21c6b48) ---
    op.add_column(
        'legal_texts',
        sa.Column(
            'type_source',
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'article_loi'::character varying"),
        ),
    )
    op.create_check_constraint(
        'ck_legal_texts_type_source',
        'legal_texts',
        _TYPE_SOURCE_CHECK,
    )

    # --- 2. ck_content_embeddings_domaine : 11 -> 16 valeurs ---
    # DROP puis ADD (et non ALTER ... DROP/ADD en une fois) : c'est la
    # forme exacte employee par h5c7d9e1f3a5 et q4d6f8a0b2c4, donc
    # sur un down/up elle est fidele a l'historique.
    op.drop_constraint('ck_content_embeddings_domaine', 'content_embeddings', type_='check')
    op.create_check_constraint(
        'ck_content_embeddings_domaine',
        'content_embeddings',
        _check_domaines(_DOMAINES_EMBEDDING),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_content_embeddings_domaine', 'content_embeddings', type_='check')
    op.create_check_constraint(
        'ck_content_embeddings_domaine',
        'content_embeddings',
        _check_domaines(_DOMAINES_EMBEDDING_AVANT),
    )
    op.drop_constraint('ck_legal_texts_type_source', 'legal_texts', type_='check')
    op.drop_column('legal_texts', 'type_source')
