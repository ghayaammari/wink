"""Decoupage d'un document genere : position des ancres -> blocs de texte.

## Pourquoi les ancres viennent des SIGNETS PDF

Le gabarit (`document_templates`) liste 29 ancres pour les statuts. Un document
reel n'en imprime que 16 : l'utilisateur decoche une partie des articles
facultatifs sur l'ecran de pause, le rendu retire les articles non retenus et
**recalcule la numerotation**. Les ancres presentes dependent donc des choix de
l'utilisateur, pas du gabarit.

Les signets PDF, eux, donnent la liste reelle : deja numerotee, dans l'ordre du
document, avec la page. Un seul code couvre tous les profils -- 16 ancres, 29
ancres, ou n'importe quoi entre les deux. Voir `constat-pdf-reel.md` § 3.1.

Corollaire : le nombre de blocs d'un document n'est pas connu a l'avance et ne
doit pas etre code en dur nulle part.

## Les 4 regles, non negociables

1. **Recherche sequentielle.** Chaque recherche commence apres le match
   precedent. Un titre cite dans le corps d'une autre clause ("conformement a
   la clause X ci-dessus") decalerait sinon tous les blocs suivants.
2. **Un libelle introuvable est DECLARE, jamais cherche ailleurs, et le
   curseur n'avance pas.** Recherche globale + repli : c'est ainsi qu'on
   attribue le texte d'un article au suivant. Un decalage silencieux est pire
   qu'un bloc absent -- il produit un rapport faux avec 100 % de confiance.
3. **Un libelle canoniquement vide ou sans alphanumerique est une ERREUR.**
   `""` et `"–"` donneraient une position 0 ou le premier tiret du document, et
   tout le decoupage partirait de la sans lever la moindre erreur. On refuse.
4. **L'ordre des positions est verifie.** Une position <= a la precedente
   signale un probleme de decoupage, pas un contenu.

## Deux regimes, un seul code

Les statuts n'impriment QUE des titres d'article (les titres de clause sont
supprimes au rendu, ils s'imprimaient en double). Le pacte imprime les titres
DE CLAUSE aussi, numerotes ("2.1 Cessions libres") ou non ("Clause d'agrement").
Le type de bloc est donc deduit du libelle, et `hierarchie_builder` le confirme
ensuite avec le gabarit : la distinction article/clause n'est pas fiable sur le
seul libelle quand le pacte ne numrote qu'une partie de ses clauses.
"""
from __future__ import annotations

import re

from agents.shared.document_processing.document_instance.bloc import (
    ANOMALIE_ORDRE_INCOHERENT,
    ANOMALIE_TITRE_ABSENT,
    ANOMALIE_TITRE_DUPLIQUE,
    TYPE_ARTICLE,
    TYPE_CLAUSE,
    TYPE_PREAMBULE,
    TYPE_SECTION,
    BlocAudit,
)
from agents.shared.document_processing.document_instance.pdf_text_extractor import (
    ExtractionPdf,
    canoniser,
    est_recherchable,
)

# Separateurs reels mesures entre le gabarit statuts (`libelle_article()` ->
# demi-cadratin) et le gabarit pacte (tiret simple, et meme un point pour
# « Article 9. Engagements »). La RECHERCHE est deja unifiee par `canoniser` ;
# ces motifs servent uniquement a classer le bloc, d'ou le caractere classe.
_SEPARATEURS = "-.\u2013\u2014"
_RE_ARTICLE = re.compile(rf"^article\s+(\d+)\s*[{_SEPARATEURS}]+\s*(.+)$", re.IGNORECASE)
# « 2.1 Cessions libres », « 9.5.1 Promesse de vente irrevocable »
_RE_CLAUSE_NUMEROTEE = re.compile(r"^(\d+(?:\.\d+)+)\s+(.+)$")


class AncreInvalideError(Exception):
    """Une ancre n'est pas cherchable (vide, ou faite uniquement de ponctuation)."""


def classer(libelle: str) -> tuple[str, str | None]:
    """(type_bloc, numero_affiche) deduits du libelle seul."""
    numero_article = _RE_ARTICLE.match(libelle)
    if numero_article:
        return TYPE_ARTICLE, numero_article.group(1)
    clause = _RE_CLAUSE_NUMEROTEE.match(libelle)
    if clause:
        return TYPE_CLAUSE, clause.group(1)
    return TYPE_SECTION, None


def _dedupliquer(ancres: list) -> list[tuple[str, int, int]]:
    """[(libelle, page, occurrences)] -- une seule entree par libelle canonique.

    Mesure sur le pacte : le rendu imprime « Article 1 » DEUX fois, avec deux
    tirets differents (« Article 1 - » et « Article 1 – »), parce que deux
    sections du gabarit portent le meme titre. Sans deduplication, la seconde
    occurrence serait introuvable apres la premiere et remonterait en
    `titre_absent` -- un faux signalement sur un document parfaitement sain.

    On garde la PREMIERE occurrence et on compte les suivantes, signalees comme
    `titre_duplique` : c'est un defaut de rendu, pas un document illisible.
    """
    vus: dict[str, int] = {}
    resultat: list[tuple[str, int, int]] = []
    for ancre in ancres:
        clef = canoniser(ancre.libelle)
        if not est_recherchable(clef):
            raise AncreInvalideError(
                f"Ancre non cherchable, page {ancre.page + 1} : {ancre.libelle!r}. "
                f"Regle 3 : un libelle vide ou uniquement ponctuel trouverait le "
                f"premier caractere du document et decalerait tout le decoupage."
            )
        if clef in vus:
            libelle, page, occurrences = resultat[vus[clef]]
            resultat[vus[clef]] = (libelle, page, occurrences + 1)
            continue
        vus[clef] = len(resultat)
        resultat.append((ancre.libelle, ancre.page, 1))
    return resultat


def splitter(extraction: ExtractionPdf) -> list[BlocAudit]:
    """Decoupe le texte en blocs. Ne leve que sur une ancre non cherchable (regle 3).

    Le bloc 0 est le `preambule` : ce qui precede la premiere ancre (titre du
    document, denomination, forme juridique, date, lieu). C'est exactement ce que
    le controle « coherence du document avec le profil » doit lire, et il
    n'existerait pas si on coupait au premier titre.
    """
    ancres = _dedupliquer(extraction.ancres)
    if not ancres:
        return [
            BlocAudit(
                ordre=0,
                libelle="(document sans signet)",
                type_bloc=TYPE_PREAMBULE,
                titre="",
                texte=extraction.texte,
                page_debut=0,
                trouve_dans_pdf=True,
                notes=["Aucun signet PDF : le document entier est traite comme un seul bloc."],
            )
        ]

    # --- recherche sequentielle (regles 1, 2, 4) ----------------------
    positions: list[int | None] = []
    curseur = 0
    for libelle, _page, _occurrences in ancres:
        clef = canoniser(libelle)
        position = extraction.texte_canonique.find(clef, curseur)
        if position < 0:
            positions.append(None)      # declare, curseur inchange (regle 2)
            continue
        positions.append(position)
        curseur = position + len(clef)

    # La fin d'un bloc localise est la position du PROCHAIN bloc localise --
    # pas celle de l'ancre suivante, qui peut etre introuvable.
    localisees = [p for p in positions if p is not None]
    frontiere_finale = len(extraction.texte_canonique)

    blocs: list[BlocAudit] = []
    if not localisees:
        blocs.append(
            BlocAudit(
                ordre=0,
                libelle="(aucune ancre localisee)",
                type_bloc=TYPE_PREAMBULE,
                titre="",
                texte=extraction.texte,
                page_debut=0,
                trouve_dans_pdf=True,
                notes=["Aucune ancre trouvee : le document n'est pas decoupable."],
            )
        )
    elif localisees[0] > 0:
        debut_reel, fin_reelle = extraction.position_reelle(0, localisees[0])
        blocs.append(
            BlocAudit(
                ordre=0,
                libelle="(preambule)",
                type_bloc=TYPE_PREAMBULE,
                titre="",
                texte=extraction.texte[debut_reel:fin_reelle],
                page_debut=0,
                trouve_dans_pdf=True,
            )
        )

    precedente = -1
    rang_localise = 0
    for indice, (libelle, page, occurrences) in enumerate(ancres):
        position = positions[indice]
        type_bloc, numero = classer(libelle)
        notes: list[str] = []
        if occurrences > 1:
            notes.append(
                f"Libelle imprime {occurrences} fois par le rendu "
                f"(tirets differents) -- conserve en une seule fois."
            )
        if position is None:
            blocs.append(
                BlocAudit(
                    ordre=len(blocs),
                    libelle=libelle,
                    type_bloc=type_bloc,
                    titre=libelle,
                    texte="",
                    page_debut=None,
                    trouve_dans_pdf=False,
                    anomalie=ANOMALIE_TITRE_ABSENT,
                    numero_affiche=numero,
                    occurrences_libelle=occurrences,
                    notes=notes,
                )
            )
            continue

        rang_localise += 1
        anomalie = ANOMALIE_TITRE_DUPLIQUE if occurrences > 1 else None
        if position <= precedente:
            anomalie = ANOMALIE_ORDRE_INCOHERENT
            notes.append("Position non strictement croissante : decoupage suspect.")
        precedente = position
        # fin du bloc = position du PROCHAIN bloc LOCALISE (une ancre
        # introuvable entre les deux ne cree pas de frontiere)
        fin_canonique = (
            localisees[rang_localise] if rang_localise < len(localisees) else frontiere_finale
        )
        debut_reel, fin_reelle = extraction.position_reelle(position, fin_canonique)
        blocs.append(
            BlocAudit(
                ordre=len(blocs),
                libelle=libelle,
                type_bloc=type_bloc,
                # Le titre vient du SIGNET, pas de la premiere ligne du texte :
                # un titre long est REPLIE par le rendu sur plusieurs lignes
                # (« Article 16 – Reprise des engagements accomplis pour le
                # compte de la Société »), et la premiere ligne du texte n'en
                # est qu'un fragment. Le signet, lui, porte le libelle complet
                # tel qu'il a ete passe au rendu.
                titre=libelle,
                texte=extraction.texte[debut_reel:fin_reelle],
                page_debut=page,
                trouve_dans_pdf=True,
                anomalie=anomalie,
                numero_affiche=numero,
                occurrences_libelle=occurrences,
                notes=notes,
            )
        )
    return blocs
