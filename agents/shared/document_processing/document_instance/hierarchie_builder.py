"""Rattachement des blocs du PDF a leur section ou clause du gabarit.

## Ce qu'il ne faut PAS faire, et pourquoi

**Rejouer le moteur de rendu** (`_assemble_document_blocks`) pour obtenir
l'identite des blocs parait evident : il produit deja `code_section` et
`code_clause`, dans l'ordre. Mesure sur le premier document reel : le rejeu
donne **15 articles, le PDF en contient 16**.

La cause n'est pas un bug du moteur : `session.reponses` a ete modifie apres la
generation (des reponses `{"inclus": false}` et `{"applicable": false}`, formes
qu'aucune version actuelle du parcours ne produit). Le gabarit, lui, n'a pas
bouge.

Autrement dit l'identite d'un document derive de trois etats -- PDF, session,
gabarit -- qui divergent dans le temps. Un audit analyse des documents generes
il y a des semaines : le parcours, le gabarit et les sessions ont bouge depuis.
**Le rejeu du moteur ne sera jamais le document.** Cette source est donc
eliminee.

## Ce qu'on fait a la place : rapprocher par TITRE

C'est l'inverse de l'intuition, et c'est ce que disent les donnees :

- le **numero** imprime est un **rang**, pas une identite. Dans un jeu ou 13
  articles sur 29 ont ete retires, « Article 8 » designe `titre_article_11`.
  Matcher le numero designe le mauvais article, silencieusement, avec un
  resultat plausible ;
- le **titre**, lui, est **unique** parmi les ancres. Les 21 titres dupliques
  du gabarit portent sur des sections de contenu, pas sur les ancres ; et le
  seul couple prefixe (forme / Forme des actions) est tranche par une
  comparaison exacte.

Et le rapprochement par titre est sur : `bloc_splitter` a localise chaque bloc
en fonction de l'endroit ou commence son titre dans le texte. Le titre est en
tete de bloc par construction.

## Regles

1. Un titre qui correspond a **exactement un** candidat est attribue.
2. Un titre qui correspond a **plusieurs** candidats n'est **jamais** devine :
   le bloc est signale ambigu et reste non cliquable.
3. Un titre sans candidat est signale orphelin : le gabarit ne connait pas ce
   qui est imprime (gabarit modifie apres generation, ou rendu specifique).
4. Aucune session n'est lue. Cette approche marche aussi pour un document
   uploade, pour lequel il n'existe aucune session.

## Le prefixe « Article n » est ce qui leve l'ambiguite

Mesure sur le gabarit des statuts : 19 `titre_affiche` en double, et surtout
**la section de contenu d'un article porte souvent le titre nu de cet article** --
la section `forme` s'appelle « Forme », la clause `forme` aussi, et l'ancre
`titre_article_1` porte « Forme » que le rendu devient « Article 1 – Forme ».

Si on comparait tout le monde sur le titre nu, ces trois secollisionneraient. Mais
ils ne s'jamais printed côte à côte : une ancre sort TOUJOURS prefixée par son
numero (`libelle_article()`), alors qu'une section de contenu et une clause
sortent avec leur titre brut.

D'ou la regle unique, et elle est sound parce qu'elle repose sur ce que le
rendu fait, pas sur une convention de notre making :

- titre du bloc **prefixé** « Article n … » -> candidats : les ANCRES seules ;
- titre du bloc **non prefixé** -> candidats : sections de contenu et clauses.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from agents.shared.document_processing.document_instance.bloc import TYPE_PREAMBULE, BlocAudit
from agents.shared.document_processing.document_instance.pdf_text_extractor import canoniser

AMBIGU = "titre_ambigu"
ORPHELIN = "titre_orphelin"

PREFIXE_ANCRE = "titre_article_"

# « Article 9 - Transmission des actions » -> « Transmission des actions »
# Le separateur varie (tiret simple sur le pacte, demi-cadratin sur les statuts,
# point pour « Article 9. Engagements ») et n'est pas fiable : c'est le TITRE
# qui sert de cle, jamais le numero.
_RE_PREFIXE_ARTICLE = re.compile(
    r"^\s*article\s+\d+\s*[-\u2013\u2014.]*\s*", re.IGNORECASE
)


def titre_sans_numero(titre: str) -> str:
    """« Article 9 – Transmission des actions » -> « Transmission des actions »."""
    return _RE_PREFIXE_ARTICLE.sub("", titre or "").strip()


@dataclass
class Candidat:
    """Un titre que le gabarit sait produire, et ce qu'il designe.

    `code_section` et `code_clause` sont independants : un titre d'ancre designe
    une section (`titre_article_7`) ; un titre de clause designe une clause du
    clausier, dont la section proprietaire n'est pas toujours deducible sans
    les reponses de session.
    """

    titre: str
    code_section: str | None = None
    code_clause: str | None = None
    article_reference: str | None = None
    ordre_gabarit: float | None = None

    @property
    def est_ancrage(self) -> bool:
        return (self.code_section or "").startswith(PREFIXE_ANCRE)

    @property
    def cible(self) -> str:
        """Ce que le candidat designe, indépendamment de la table ou il vient.

        Une section et la clause qu'elle porte portent souvent le MEME nom
        (`cessions_libres_chapeau` est a la fois un `code_section` et un
        `code_clause`). Les compter pour deux reviendrait a signaler une
        ambiguite inexistante.
        """
        return self.code_clause or self.code_section or ""

    def cle(self, avec_prefixe: bool) -> str:
        if avec_prefixe:
            return canoniser(titre_sans_numero(self.titre))
        return canoniser(self.titre or "")


def _indexer(candidats: list[Candidat], avec_prefixe: bool) -> dict[str, list[Candidat]]:
    index: dict[str, list[Candidat]] = {}
    for candidat in candidats:
        if candidat.est_ancrage != avec_prefixe:
            continue
        cle = candidat.cle(avec_prefixe)
        if not cle:
            continue
        index.setdefault(cle, []).append(candidat)
    return index


def attribuer(blocs: list[BlocAudit], candidats: list[Candidat]) -> list[BlocAudit]:
    """Rattache chaque bloc a son `code_section` / `code_clause`. Modifie `blocs`.

    Le bloc `preambule` n'est pas traite : il ne porte pas de titre, et son
    contenu (titre du document, denomination, forme) n'appartient a aucune
    section du gabarit.
    """
    index_ancres = _indexer(candidats, avec_prefixe=True)
    index_autres = _indexer(candidats, avec_prefixe=False)
    for bloc in blocs:
        if bloc.type_bloc == TYPE_PREAMBULE or not bloc.titre:
            continue
        prefixe = bool(_RE_PREFIXE_ARTICLE.match(bloc.titre))
        index = index_ancres if prefixe else index_autres
        cle = (
            canoniser(titre_sans_numero(bloc.titre))
            if prefixe
            else canoniser(bloc.titre)
        )
        trouves = index.get(cle, [])
        if not trouves:
            bloc.notes.append(
                f"({ORPHELIN}) Aucun titre du gabarit ne correspond a "
                f"{bloc.titre!r} : bloc non rattache."
            )
            continue
        # Plusieurs candidats ne sont ambigus que s'ils designent des
        # CIBLES differentes. Une section et la clause qu'elle porte partagent
        # le meme identifiant : ce n'est pas une ambiguite, c'est la meme cible
        # decrite deux fois, et on reunit les deux informations.
        cibles: dict[str, list[Candidat]] = {}
        for candidat in trouves:
            cibles.setdefault(candidat.cible, []).append(candidat)
        if len(cibles) > 1:
            bloc.notes.append(
                f"({AMBIGU}) {len(cibles)} cibles distinctes portent le titre "
                f"{bloc.titre!r} ({', '.join(sorted(cibles))}) : bloc non rattache, "
                f"aucun choix arbitraire."
            )
            continue
        for candidat in next(iter(cibles.values())):
            bloc.code_section = bloc.code_section or candidat.code_section
            bloc.code_clause = bloc.code_clause or candidat.code_clause
            bloc.article_reference = bloc.article_reference or candidat.article_reference
            bloc.ordre_gabarit = bloc.ordre_gabarit or candidat.ordre_gabarit
    return blocs
