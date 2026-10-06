"""Articles à collecter pour les règles de résolution de conflit entre clauses
(service 1.1.17 — `document_audit_agent`, contrôle C-11 `contradictions_clauses`,
table `regles_conflict`) — pure donnée, même séparation que
`articles_obligations_statuts.py`.

Code civil 1188 à 1192 : section « L'interprétation du contrat » (réforme de
2016). 1194 (le contrat oblige aussi aux suites que donnent l'équité, l'usage ou
la loi) fonde la règle `silence`. On ne connaît PAS l'identifiant LEGISCTA de cette section et on ne le
devine pas : le script de collecte télécharge le Code civil entier (déjà fait
pour 1835/1838, mis en cache) et sélectionne les articles par numéro.

La règle `specifique` n'a aucun article ici (principe de doctrine, base_legale
NULL) ; `complementaire`, `silence` et `redaction_ecrit` s'appuient sur 1189,
1194 et 1192. 1188, 1190 et 1191 sont collectés mais ne fondent aucune règle pour
l'instant. Si la lecture des textes fait apparaître un autre article utile, il
s'ajoute à cette liste, pas ailleurs.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ArticleParId:
    numero: str  # garde-fou : le numéro renvoyé par l'API doit correspondre
    legifrance_article_id: str
    sous_theme: str
    formes: list[str]


@dataclass(frozen=True)
class ArticleCodeCivil:
    numero: str
    sous_theme: str
    formes: list[str]


_FORMES = ["SAS", "SASU", "SARL", "EURL"]  # même périmètre que 1835/1838 (droit commun des contrats)

ARTICLES_CODE_CIVIL = [
    ArticleCodeCivil(numero, "interpretation_contrat", _FORMES)
    for numero in ("1188", "1189", "1190", "1191", "1192")
]

# 1194 est dans une autre section (« Force obligatoire », 1193 à 1195) : récupéré
# seul par son identifiant, lu sur la page legifrance.gouv.fr le 04/10/2026.
# Appel plus léger que le téléchargement du Code civil entier (l'API limite le débit).
ARTICLES_PAR_ID = [
    ArticleParId("1194", "LEGIARTI000032041309", "interpretation_contrat", _FORMES),
]
