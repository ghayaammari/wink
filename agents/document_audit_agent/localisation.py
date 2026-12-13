"""Où se trouve, dans le document imprimé, un passage cité par un contrôle LLM ?

Réponse donnée à l'entrepreneur, pour chaque passage d'une anomalie :

- la **phrase complète** (pas le fragment que le modèle a recopié) ;
- le **titre imprimé** de la clause, précédé de celui de son article quand il y en a un
  (« Article 12 – Direction › Révocation pour justes motifs ») ;
- la **page** (à partir de 1, comme dans un lecteur PDF) où la phrase commence.

## Pourquoi le code, jamais le modèle

Le modèle choisit où couper sa citation et peut se tromper sur un titre. Le code, lui,
retrouve la citation dans le texte du bloc (déjà vérifiée par `citation_retrouvee`),
élargit jusqu'aux bornes de la phrase, lit le titre imprimé dans le bloc et cherche la
page dans le texte page par page du PDF. Ce module ne dépend d'aucun contrôle : C-01,
C-11 ou un futur contrôle LLM l'utilisent tel quel.

## Limites connues (dites, pas cachées)

- **Bornes de phrase** : un point suivi d'une majuscule termine la phrase, sauf après une
  abréviation courante (« art. », « n° ») ou une initiale. Un texte qui s'écarte de ces
  usages (liste à puces sans point, abréviation rare) donne une « phrase » trop courte ou
  trop longue. Au-delà de `MAX_CARACTERES_PHRASE`, on garde la citation du modèle.
- **Page** : cherchée à partir de la page du titre du bloc, sur le début de la phrase. Si
  le début de la phrase n'est retrouvé dans aucune page (en-tête de page coupant la
  phrase, texte altéré), on rend la page du titre et `page_exacte` vaut `False` : le
  rapport dit alors « à partir de la page N ».
- **Article parent** : le dernier bloc de type « article » qui précède dans le document.
  Valable tant que le PDF liste ses signets dans l'ordre d'impression, ce que le découpage
  suppose déjà.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from agents.document_audit_agent.llm_commun import compacter
from agents.shared.document_processing.document_instance.bloc import TYPE_ARTICLE
from agents.shared.document_processing.document_instance.hierarchie_builder import (
    titre_sans_numero,
)
from agents.shared.document_processing.document_instance.pdf_text_extractor import canoniser

MAX_CARACTERES_PHRASE = 600
"""Une « phrase » plus longue est presque sûrement deux phrases mal séparées : on garde
alors la citation du modèle plutôt que d'afficher un paragraphe."""
LONGUEURS_DE_RECHERCHE_PAGE = (80, 30)
"""Combien de caractères (compactés) du début de la phrase on cherche dans chaque page. Le
second essai, plus court, rattrape une phrase dont le début est suivi d'un saut de page."""
MIN_CARACTERES_RECHERCHE_PAGE = 15

_ABREVIATIONS = frozenset({
    "art", "al", "n", "no", "mme", "mlle", "mm", "dr", "me", "cf", "ex", "p", "pp",
    "ss", "vs", "env", "civ", "com", "ch", "chap", "sect",
})
"""Un point après l'un de ces mots ne termine pas la phrase (« art. 1189 du Code »)."""
_OUVERTURES = "«“\"("
"""Hors majuscule, ce qui peut commencer une nouvelle phrase."""
_RE_PUCE = re.compile(r"(?<!\S)(?:\d{1,2}\s?[°ºo]|[a-z]\))(?=\s+[A-ZÉÈÀÂÎÔÛ«(])")
"""Début d'un point d'une énumération : « 1o Les apports… », « 2° … », « a) … ». Chaque
point est traité comme une phrase : une énumération sans point final (mesuré sur les statuts :
« 1o … 0 euros 2o … 0 euros ») donnerait sinon un seul bloc d'un paragraphe."""
_RE_NUMEROTATION = re.compile(r"^\s*\d+(?:\.\d+)+\s+")
MIN_CARACTERES_TITRE_AU_MILIEU = 15
"""Un titre n'est cherché AU MILIEU du texte du bloc que s'il est assez long pour ne pas
se confondre avec un mot du corps (« Durée » est aussi dans « la durée de la société »)."""


# ------------------------------------------------------------------ texte compacté


def _compacter_avec_positions(texte: str) -> tuple[str, list[int]]:
    """Même forme que `llm_commun.compacter` (minuscules, sans accents, lettres et chiffres
    seuls), et la position d'origine de chaque caractère gardé : c'est ce qui permet de
    retrouver OÙ une citation se trouve dans le texte réel. Un test garantit que les deux
    formes restent identiques."""
    compact: list[str] = []
    positions: list[int] = []
    for position, caractere in enumerate(texte or ""):
        for decompose in unicodedata.normalize("NFD", caractere):
            if unicodedata.category(decompose) == "Mn":
                continue
            decompose = decompose.lower()
            if "a" <= decompose <= "z" or "0" <= decompose <= "9":
                compact.append(decompose)
                positions.append(position)
    return "".join(compact), positions


# ---------------------------------------------------------------- phrase complète


def _mot_avant(texte: str, i: int) -> str:
    j = i
    while j > 0 and texte[j - 1].isalpha():
        j -= 1
    return texte[j:i]


def _caractere_apres_espaces(texte: str, i: int) -> str | None:
    while i < len(texte) and texte[i].isspace():
        i += 1
    return texte[i] if i < len(texte) else None


def _fins_de_phrase(texte: str, debut: int) -> list[int]:
    """Les positions où une phrase se termine (et où la suivante commence), à partir de
    `debut` : juste après un point de fin de phrase, ou juste avant un point d'énumération."""
    fins = []
    for i in range(debut, len(texte)):
        if texte[i] not in ".!?":
            continue
        if i + 1 < len(texte) and not texte[i + 1].isspace():
            continue  # « 10.000 », « 1.2 » : un point collé à ce qui suit
        if texte[i] == ".":
            mot = _mot_avant(texte, i)
            if len(mot) == 1 or mot.lower() in _ABREVIATIONS:
                continue  # initiale ou abréviation
        suivant = _caractere_apres_espaces(texte, i + 1)
        if suivant is not None and not (suivant.isupper() or suivant in _OUVERTURES):
            continue  # la phrase continue en minuscule
        fins.append(i + 1)
    fins.extend(m.start() for m in _RE_PUCE.finditer(texte, debut) if m.start() > debut)
    return sorted(set(fins))


def _debut_du_corps(positions: list[int], compact: str, titre: str | None, avant: int) -> int:
    """Position, dans le texte réel, juste après le titre imprimé du bloc ; 0 si on ne le
    retrouve pas. `avant` : position (dans `compact`) où commence la citation.

    Le titre n'est pas une phrase du corps. Il est le plus souvent en tête du texte, mais
    mesuré sur les statuts réels : (1) le texte d'une clause peut commencer SANS son numéro
    (titre « 6.3 Récapitulation… », texte « Récapitulation… ») ; (2) une note du gabarit peut
    précéder le titre (« …le patron ci-après) 6.1 Apports en numéraire Jean apporte… »). On
    essaie donc le titre complet puis sans numéro, en tête de texte d'abord, puis (titres
    longs seulement) plus loin, tant que c'est avant la citation."""
    formes = []
    for forme in (titre or "", _RE_NUMEROTATION.sub("", titre or ""), titre_sans_numero(titre or "")):
        compacte = compacter(forme)
        if compacte and compacte not in formes:
            formes.append(compacte)
    for compacte in formes:
        if compact.startswith(compacte) and len(compacte) < len(positions):
            return positions[len(compacte)]
    for compacte in formes:
        if len(compacte) < MIN_CARACTERES_TITRE_AU_MILIEU:
            continue
        place = compact.find(compacte)
        fin = place + len(compacte)
        if place >= 0 and fin <= avant and fin < len(positions):
            return positions[fin]
    return 0


def phrase_complete(texte_bloc: str, citation: str, titre: str | None = None) -> str | None:
    """La ou les phrases entières qui contiennent `citation`, sur une seule ligne.

    `None` si la citation n'est pas retrouvée, empiète sur le titre, ou si le résultat
    dépasse `MAX_CARACTERES_PHRASE` : l'appelant garde alors la citation du modèle."""
    compact, positions = _compacter_avec_positions(texte_bloc)
    voulue = compacter(citation)
    place = compact.find(voulue) if voulue else -1
    if place < 0:
        return None
    debut_citation = positions[place]
    fin_citation = positions[place + len(voulue) - 1] + 1
    debut_corps = _debut_du_corps(positions, compact, titre, place)
    if debut_citation < debut_corps:
        return None
    fins = _fins_de_phrase(texte_bloc, debut_corps)
    debuts = [debut_corps, *fins]
    fins_etendues = [*fins, len(texte_bloc)]
    premiere = max(k for k, debut in enumerate(debuts) if debut <= debut_citation)
    derniere = next(k for k in range(premiere, len(fins_etendues)) if fins_etendues[k] >= fin_citation)
    phrase = " ".join(texte_bloc[debuts[premiere]:fins_etendues[derniere]].split())
    if not phrase or len(phrase) > MAX_CARACTERES_PHRASE:
        return None
    return phrase


# ------------------------------------------------------------------------- page


def page_de_la_phrase(
    pages: list[str], phrase: str, page_debut: int | None
) -> tuple[int | None, bool]:
    """`(numéro de page à partir de 1, la phrase y a-t-elle été retrouvée ?)`.

    `page_debut` est la page du TITRE du bloc, comptée à partir de 0 (convention de
    `BlocAudit`). La phrase est cherchée sur cette page puis les suivantes. Introuvable :
    on rend la page du titre, avec `False`. Bloc sans page connue : `(None, False)`."""
    if page_debut is None:
        return None, False
    depart = max(0, page_debut)
    repli = (depart + 1, False)
    compact_phrase = compacter(phrase)
    for longueur in LONGUEURS_DE_RECHERCHE_PAGE:
        debut = compact_phrase[:longueur]
        if len(debut) < MIN_CARACTERES_RECHERCHE_PAGE:
            continue
        for numero in range(depart, len(pages)):
            if debut in compacter(pages[numero]):
                return numero + 1, True
    return repli


# ----------------------------------------------------------------------- chemin


def chemin_du_bloc(blocs: list, bloc) -> str:
    """Le titre imprimé du bloc, précédé de celui de son article : « Article 12 – Direction
    › Révocation pour justes motifs ». Un article n'a pas de parent ; un bloc dont le titre
    redit celui de son article n'est pas écrit deux fois."""
    libelle = bloc.titre or bloc.libelle or "Passage sans titre"
    if bloc.type_bloc == TYPE_ARTICLE:
        return libelle
    precedents = [b for b in blocs if b.ordre < bloc.ordre and b.type_bloc == TYPE_ARTICLE]
    if not precedents:
        return libelle
    parent = max(precedents, key=lambda b: b.ordre)
    if canoniser(titre_sans_numero(parent.titre)) == canoniser(libelle):
        return parent.titre
    return f"{parent.titre} › {libelle}"


# ------------------------------------------------------------------ emplacement


@dataclass(frozen=True)
class Emplacement:
    """Où se trouve un passage, tel que l'entrepreneur le lira."""

    phrase: str
    chemin: str
    page: int | None
    page_exacte: bool

    def libelle(self) -> str:
        """« Article 12 – Direction › Révocation (page 7) » : l'endroit, sans la phrase. Sans
        page si le bloc n'en a pas."""
        return self.chemin if self.page is None else f"{self.chemin} (page {self.page})"

    def note(self) -> str:
        """La phrase complète et son endroit. Si la page de la PHRASE n'a pas été retrouvée,
        la page rendue est celle du titre, et on écrit « à partir de la page N » : la phrase
        peut se trouver plus loin dans la même section."""
        if self.page is None or self.page_exacte:
            return f"« {self.phrase} » — {self.libelle()}"
        return f"« {self.phrase} » — {self.chemin} (à partir de la page {self.page})"


def localiser(blocs: list, pages: list[str], bloc, citation: str) -> Emplacement:
    """L'emplacement d'une citation prouvée dans `bloc`."""
    phrase = phrase_complete(bloc.texte, citation, bloc.titre) or " ".join(citation.split())
    page, exacte = page_de_la_phrase(pages, phrase, bloc.page_debut)
    return Emplacement(phrase, chemin_du_bloc(blocs, bloc), page, exacte)
