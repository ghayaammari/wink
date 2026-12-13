"""Articles à collecter pour la checklist légale des statuts de SAS
(service 1.1.17, contrôle C-01) — pure donnée, même séparation que
`blocs_formes_juridiques.py`.

Ce qui manque dans `legal_texts` après vérification (SQL du 04/10/2026 :
L210-2, L227-5, L227-6 et L227-9 sont déjà présents et `valide_humain`) :

- Code civil 1835 et 1838 : le bloc Code civil 1832-1844 avait été écarté de
  `blocs_formes_juridiques.py`. On les retrouve dans ce bloc (section déjà
  identifiée, `consult/legiPart` déjà vérifié par un vrai appel pour le Code de
  commerce ; l'identifiant de section Code civil n'a pas été testé seul).
- Code de commerce R224-2 (partie réglementaire, chapitre IV « dispositions
  générales applicables aux sociétés par actions ») : récupéré par identifiant
  LEGIARTI, trouvé par recherche web (URL doctrine.fr) le 04/10/2026, PAS
  vérifié par un vrai appel — `consult/getArticle` n'a jamais été testé.

R224-2 s'applique à la SAS par L227-1 al. 3 (texte de L227-1 lu en base) :
les règles des sociétés anonymes sont applicables « dans la mesure où elles
sont compatibles », sauf L224-2, L225-14 al. 2, L225-17 à L225-126, L225-243,
L233-8 I et L236-17. R224-2 n'est pas dans cette liste. Reste à confirmer la
compatibilité de chaque mention en lisant son texte exact.
"""
from dataclasses import dataclass

_CODE_CIVIL = "LEGITEXT000006070721"

# Livre III, Titre IX, Chapitre I (1832-1844) — trouvé lors de la 1ère version
# à 14 blocs (voir blocs_formes_juridiques.py), jamais collecté.
SECTION_CODE_CIVIL_SOCIETE = "LEGISCTA000006136390"


@dataclass(frozen=True)
class ArticleDansBloc:
    code_source: str
    numero: str
    sous_theme: str
    formes: list[str]


@dataclass(frozen=True)
class ArticleParId:
    code_source: str
    numero: str  # garde-fou : le numéro renvoyé par l'API doit correspondre
    legifrance_article_id: str
    sous_theme: str
    formes: list[str]


CODE_CIVIL_SOURCE_ID = _CODE_CIVIL
ARTICLES_CODE_CIVIL = [
    ArticleDansBloc("Code civil", "1835", "mentions_statuts", ["SAS", "SASU", "SARL", "EURL"]),
    ArticleDansBloc("Code civil", "1838", "duree_societe", ["SAS", "SASU", "SARL", "EURL"]),
]
ARTICLES_PAR_ID = [
    ArticleParId("Code de commerce", "R224-2", "LEGIARTI000006260634", "mentions_statuts", ["SAS", "SASU"]),
]
