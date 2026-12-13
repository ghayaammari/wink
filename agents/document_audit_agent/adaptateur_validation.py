"""L'adaptateur : de l'audit vers la validation.

## Le problème qu'il résout, en une phrase

Sept contrôles de `document_generation_validation` sont déjà écrits et testés,
mais ils lisent la **session de rédaction** — et un audit n'a pas la session, il
a le PDF.

## Pourquoi on ne rejoue pas la session

Parce qu'elle a bougé depuis la génération. Le fait est mesuré (voir
`constat-pdf-reel.md` § 7) : rejouer le parcours ne redonne pas le document. La
session décrit ce que l'entrepreneur a **retapé**, pas ce qui a été **imprimé**.

## Ce qu'on utilise à la place

L'instantané figé. Il porte exactement la même information, sous une forme plus
fiable, et il ne bouge plus :

| Dans `ContexteValidation` | Dans l'instantané figé |
|---|---|
| `reponse["valeurs"]` | `nom_variable` + `valeur` |
| `reponse["code_clause"]` | `code_clause` |
| `reponse["inclus"]` | la section est dans `sections_presentes` |
| `saisie_utilisateur` | `saisie_manuellement` |

Un bénéfice inattendu : alimentés par l'instantané figé, ces contrôles vérifient
**le document tel qu'il a été imprimé**, alors qu'auparavant ils vérifiaient ce
que l'entrepreneur avait tapé. Pour un audit, c'est plus juste, pas moins.

## Une seule section n'est pas reproductible

`controle_juridique_attente` cherche le marqueur `controle_juridique_en_attente`
dans la réponse d'une section. Ce marqueur est un fait **de session** : il dit
qu'un champ attend une décision de droit. L'instantané figé ne le contient pas,
et personne ne peut le reconstruire après coup.

Ce contrôle ne remarquera donc rien dans l'audit. C'est un « pas vérifiable », pas
un « tout va bien » : C-08 le dit dans son périmètre.

## Pourquoi seules les sections qui ont produit une valeur sont passées

`ContexteValidation.sections` ne contenait, dans le service existant, que les
sections présentes dans `reponses`. Une section qui n'a produit aucune valeur
n'a pas de preuve d'avoir été imprimée : son texte, quand il y en a un, vient du
code du générateur (voir `coherence_sections.py`).

Passer une section vide à `correction_renvois` lui ferait proposer une correction
de texte pour une clause qui n'est peut-être pas dans le document. Les sections
retenues sont donc celles qui ont produit au moins une valeur figée — la preuve
exacte et durable de leur présence.
"""
from __future__ import annotations

import re

from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_generation_validation.contexte import (
    AssocieContexte,
    BlocContexte,
    ContexteValidation,
    DirigeantContexte,
    SectionContexte,
)
from agents.document_generation_validation.probleme import (
    CIBLE_PAGE,
    CIBLE_SECTION,
    GRAVITE_AVERTISSEMENT,
    GRAVITE_BLOQUANT,
    Probleme,
)

# La gravité d'un `Probleme` n'a que deux valeurs ; l'audit en a trois. Le
# mapping est explicite et incomplet **délibérément** : « avertissement » ne veut
# pas dire « mineur » chez nous, et l'inverse n'est pas vrai non plus.
GRAVITE_PROBLEME_VERS_ANOMALIE = {
    GRAVITE_BLOQUANT: "bloquant",
    GRAVITE_AVERTISSEMENT: "important",
}
CIBLE_VERS_ANOMALIE = {
    CIBLE_SECTION: "valeur",
    CIBLE_PAGE: "document",
}

# Les outils de validation écrivent pour un document qui N'EXISTE PAS ENCORE :
# « Sans cette information, les statuts afficheraient « (date de naissance non
# renseignée) » à cet endroit. »
#
# Dans un audit le document existe, et il imprime DÉJÀ ce texte. Le constat est
# donc réel — mais le temps du verbe est faux, et un utilisateur qui lit
# « afficheraient » ne peut pas savoir si le problème est dans son document ou
# dans un futur document qu'il n'a pas encore généré.
#
# On réécrit ces messages ICI, et nulle part ailleurs. C'est la seule différence
# entre les deux agents qui se voie dans la langue, donc c'est la bonne couche :
# on ne touche pas aux outils, qui restentexactly ce qu'ils sont en production.
# `{trou}` est le texte réellement imprimé, relu dans le message d'origine.
MESSAGES_ADAPTES: dict[str, tuple[str, str]] = {
    "document_texte_manquant": (
        "Information manquante : {champ}",
        "Le document imprime « {trou} » : {champ} n'a pas été renseigné.",
    ),
}

_RE_GUILLEMETS = re.compile(r"[«“\"](.+?)[»”\"]")


def _adapter_message(probleme: Probleme) -> tuple[str, str]:
    """(message_court, message) dans le temps de l'audit, ou l'original."""
    regle = MESSAGES_ADAPTES.get(probleme.code)
    if regle is None:
        return probleme.message_court, probleme.message
    trou = _RE_GUILLEMETS.search(probleme.message or "")
    if trou is None:
        # Le format a changé : on ne devine pas, on garde le message d'origine.
        return probleme.message_court, probleme.message
    # L'outil met des espaces à l'intérieur des guillemets ; on ne les reproduit
    # pas dans le nôtre, ou le message s'affiche avec «  (texte)  ».
    imprime = trou.group(1).strip()
    return regle[0].format(
        champ=probleme.champ or "cette information",
        trou=imprime,
    ), regle[1].format(
        # En milieu de phrase, une majuscule fait tache : l'outil capitalise le
        # nom du champ pour son titre de ligne, pas pour une phrase.
        champ=(probleme.champ or "cette information").lower(),
        trou=imprime,
    )


def vers_contexte_validation(contexte: ContexteAudit) -> ContexteValidation:
    """Construit le contexte que les 7 contrôles existants attendent.

    Aucune lecture base, aucun appel LLM, aucun rendu. Une dérivation pure
    depuis ce que l'audit a déjà chargé.
    """
    sections = []
    for code in sorted(contexte.sections_presentes):
        valeurs = contexte.valeurs_de_section(code)
        if not valeurs:
            # Pas de valeur figée = pas de preuve que la section ait été
            # imprimée. Voir la docstring.
            continue
        reponse: dict = {
            "inclus": True,
            "valeurs": {v.nom_variable: v.valeur for v in valeurs},
        }
        code_clause = next((v.code_clause for v in valeurs if v.code_clause), None)
        if code_clause:
            reponse["code_clause"] = code_clause
        gabarit = contexte.section(code)
        sections.append(
            SectionContexte(
                code_section=code,
                libelle=_libelle(contexte, code),
                reponse=reponse,
                saisie_utilisateur=any(v.saisie_manuellement for v in valeurs),
            )
        )

    # Les numéros d'articles LOGIQUES (clausier) que le document contient. None
    # quand le document n'en a pas — c'est ce que le service existant fait pour
    # le pacte, et `correction_renvois` s'en sert pour ne rien proposer.
    articles = {
        bloc.article_reference for bloc in contexte.blocs if bloc.article_reference
    }

    return ContexteValidation(
        document_type=contexte.document_type,
        sections=sections,
        clauses=dict(contexte.clauses),
        associes=[
            AssocieContexte(
                id="",
                nom=nom or "",
                type_apport=type_apport,
                pourcentage_capital=pourcentage,
            )
            for nom, pourcentage, type_apport, _pacte in contexte.profil.associes
        ],
        dirigeants=[
            DirigeantContexte(role=role or "", nom=nom or "", duree_fonctions=duree)
            for role, nom, duree in contexte.profil.dirigeants
        ],
        capital_social=contexte.profil.capital_social,
        blocs=[BlocContexte(code_section=b.code_section, texte=b.texte) for b in contexte.blocs],
        articles_presents=articles or None,
        corrections_texte=[],
    )


def _libelle(contexte: ContexteAudit, code_section: str) -> str:
    """Un libellé lisible : le titre de la section, ou celui de son bloc."""
    gabarit = contexte.section(code_section)
    for bloc in contexte.blocs:
        if bloc.code_section == code_section and bloc.titre:
            return bloc.titre
    if gabarit is not None and gabarit.titre:
        return gabarit.titre
    return code_section


def depuis_probleme(
    probleme: Probleme, code_controle: str, *, famille: str
) -> "Anomalie":  # noqa: F821
    """Convertit un `Probleme` de validation en `Anomalie` d'audit.

    Les deux formats disent la même chose — un code, un message, une cible, une
    gravité — mais ils ne sont pas compatibles : les valeurs de gravité et de
    cible n'ont pas les mêmes noms. Toute la conversion est ici, pour qu'un
    contrôle qui réutilise un outil étranger n'ait pas à la réinventer.
    """
    from agents.document_audit_agent.anomalie import (
        CONFIANCE_HAUTE,
        SOURCE_CODE,
        Anomalie,
    )

    court, message = _adapter_message(probleme)
    return Anomalie(
        code=probleme.code,
        message_court=court,
        message=message,
        gravite=GRAVITE_PROBLEME_VERS_ANOMALIE.get(probleme.gravite, "important"),
        code_controle=code_controle,
        famille=famille,
        cible_type=CIBLE_VERS_ANOMALIE.get(probleme.cible_type, "document"),
        cible=probleme.cible,
        cible_libelle=probleme.cible_libelle,
        champ=probleme.champ,
        valeur_actuelle=probleme.valeur_actuelle,
        qui_intervient="entrepreneur",
        source=SOURCE_CODE,
        confiance=CONFIANCE_HAUTE,
        notes=[probleme.base_legale] if probleme.base_legale else [],
    )
