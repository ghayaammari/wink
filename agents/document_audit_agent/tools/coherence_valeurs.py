"""C-07 — La cohérence entre les variables du document.

## Ce que ce contrôle est

Il ne vérifie **rien** de nouveau. Il appelle quatre contrôles qui existent déjà,
sont testés, et sont en production : ceux de `agents/document_generation_validation`.

| Outil réutilisé | Ce qu'il attrape |
|---|---|
| `coherence_apports` | Les apports des associés ne font pas le capital |
| `chronologie_dates` | Les dates ne sont pas dans un ordre possible |
| `dirigeants_selon_articles` | Les articles exigent un dirigeant, le document n'en nomme pas |
| `dispense_commissaire` | Apports en numéraire sans le dispositif de dispense |

## Pourquoi réutiliser plutôt que réécrire

Réécrire ces quatre contrôles serait recopier quatre fois la même erreur : ils
lisent des noms de variables précis (`somme#1`, `date_certificat#1`,
`duree_fonctions_president`), et ces noms changent avec le gabarit. Un contrôle
écrit à la main sur ces noms devient faux au premier gabarit mis à jour, et le
faux devient silencieux.

Un contrôle réutilisé, lui, reste juste parce que la source de vérité est
partagée.

## Le gain, qui n'est pas que le nombre de contrôles

Alimentés par l'instantané figé, ces quatre contrôles vérifient **le document
tel qu'il a été imprimé**. Alimentés par la session — comme ils le sont
aujourd'hui — ils vérifient **ce que l'entrepreneur avait tapé** le jour de la
génération. Pour un audit, c'est la première des deux questions qui compte.

## Ce qui change pour eux : le périmètre

Ils lisent `ContexteValidation`, pas `ContexteAudit`. La traduction est faite par
`adaptateur_validation.py`, qui dérive tout de l'instantané figé — jamais de la
session. Aucune lecture base depuis l'agent, aucun appel LLM, aucun rendu.

Leurs `Probleme` sont convertis en `Anomalie` par le même fichier. Les gravités
n'ont pas les mêmes noms dans les deux formats, et le mapping est explicite.
"""
from __future__ import annotations

import logging

from agents.document_audit_agent.adaptateur_validation import (
    depuis_probleme,
    vers_contexte_validation,
)
from agents.document_audit_agent.anomalie import (
    FAMILLE_INT,
    Anomalie,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit

# Les outils sont importés comme MODULES, pas comme fonctions : chacun expose
# `NOM`, `LIBELLE` et `executer()`. Importer la fonction aurait perdu les deux
# premiers, qui servent au périmètre et aux messages.
from agents.document_generation_validation.tools.statuts import (
    chronologie_dates,
    coherence_apports,
    dirigeants_selon_articles,
    dispense_commissaire,
)

logger = logging.getLogger(__name__)

NOM = "coherence_valeurs"
LIBELLE = "Cohérence entre les variables du document"
CODE_CONTROLE = "C-07"

OUTILS = (
    coherence_apports,
    chronologie_dates,
    dirigeants_selon_articles,
    dispense_commissaire,
)


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    if not OUTILS:
        return []

    # Une seule conversion pour les quatre outils : elle n'est pas gratuite, et
    # surtout elle doit porter le MÊME état pour les quatre. Convertir quatre
    # fois donnerait quatre contextes parfois légèrement différents — et un
    # rapport qui se contredit lui-même.
    contexte_validation = vers_contexte_validation(contexte)

    anomalies: list[Anomalie] = []
    for outil in OUTILS:
        try:
            problemes = outil.executer(contexte_validation, list(anomalies))
        except Exception:  # noqa: BLE001
            # Un outil repris qui casse ne doit pas faire tomber le contrôle
            # entier : les trois autres sont exacts. Le motif remonte dans le
            # périmètre, via `note_perimetre`.
            logger.exception("Outil de validation %s en echec", outil.NOM)
            anomalies.append(
                Anomalie(
                    code=f"outil_{outil.NOM}_indisponible",
                    message_court="Vérification indisponible",
                    message=(
                        f"La vérification « {outil.LIBELLE} » n'a pas pu être "
                        f"exécutée sur ce document. Les autres vérifications de ce "
                        f"contrôle ont bien eu lieu."
                    ),
                    gravite="important",
                    code_controle=CODE_CONTROLE,
                    famille=FAMILLE_INT,
                    cible_type="document",
                    qui_intervient="entrepreneur",
                    source="code",
                    confiance="haute",
                    incertitude=f"Outil {outil.NOM} : erreur interne.",
                )
            )
            continue
        anomalies.extend(
            depuis_probleme(probleme, CODE_CONTROLE, famille=FAMILLE_INT) for probleme in problemes
        )
    return anomalies


def note_perimetre(contexte: ContexteAudit) -> str | None:
    """Ce que C-07 ne couvre pas, et qu'il faut dire.

    Les quatre outils repris portent sur des variables **des statuts** :
    `somme#1`, `date_certificat#1`, `duree_fonctions_president`. Sur un pacte
    ils ne trouvent rien — et une liste vide y est indiscernable d'un pacte
    conforme. C'est exactement le faux silence que l'agent existe pour éviter.
    """
    if contexte.document_type != "pacte_fondateurs":
        return None
    return (
        "Les quatre vérifications reprises portent sur des variables propres aux "
        "statuts (apports, dates de certificat, dirigeants, commissaire aux apports) : "
        "elles n'ont rien à vérifier sur un pacte des fondateurs. C-07 n'a donc "
        "porté sur aucun point de ce document."
    )
