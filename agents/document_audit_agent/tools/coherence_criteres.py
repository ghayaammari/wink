"""C-08 — Les renvois, les critères de validité et le texte imprimé.

## Ce que ce contrôle est

Comme C-07, il ne vérifie rien de nouveau : il appelle trois contrôles déjà
écrits et testés.

| Outil réutilisé | Ce qu'il attrape |
|---|---|
| `filet_placeholders` | Une variable a fuité à l'impression : le PDF porte `{{denomination}}` au lieu du nom de la société |
| `correction_renvois` | Un renvoi pointe dans le vide : « conformément à l'article 5 » alors que l'article 5 n'est pas dans le document |
| `controle_juridique_attente` | Un champ attend une décision de droit que le code ne peut pas trancher |

## `filet_placeholders` est le plus direct des sept

Il ne lit que `contexte.blocs[].texte` — c'est-à-dire le texte imprimé. Aucune
valeur, aucun profil, aucune interprétation. C'est le contrôle qui correspond le
plus exactement à ce qu'un utilisateur voit en ouvrant son PDF.

## `correction_renvois` est le seul qui ÉCRIT

C'est le seul des sept qui ajoute une entrée à `contexte.corrections_texte` : des
corrections décidées par le code, que le backend applique au document final.

L'audit, lui, **ne corrige rien**. Il n'enregistre pas ces corrections, et ne
les propose pas : corriger un document déposé n'a pas de sens, et l'audit a pour
rôle de dire ce qui ne va pas, pas de le réparer. L'adaptateur crée donc un
contexte neuf à chaque appel, et ce qui est écrit dedans est jeté.

C'est une divergence volontaire entre les deux agents, et elle est écrite ici
pour qu'on ne la découvre pas dans six mois en se demandant pourquoi l'audit
modifie des documents.

## `controle_juridique_attente` ne peut pas fonctionner ici

Il cherche le marqueur `controle_juridique_en_attente` dans la réponse d'une
section. Ce marqueur est un fait **de session** : il dit qu'un champ attend une
décision de droit. L'instantané figé ne le contient pas et personne ne peut le
reconstruire après coup.

Ce contrôle ne remarquera donc rien dans l'audit. C'est un « pas vérifiable », pas
un « tout va bien » : `note_perimetre()` le dit dans le périmètre.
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

# Modules, pas fonctions : voir la note dans `coherence_valeurs.py`.
from agents.document_generation_validation.tools.commun import (
    controle_juridique_attente,
    correction_renvois,
    filet_placeholders,
)

logger = logging.getLogger(__name__)

NOM = "coherence_criteres"
LIBELLE = "Renvois, critères de validité et texte imprimé"
CODE_CONTROLE = "C-08"

OUTILS = (
    filet_placeholders,
    correction_renvois,
    controle_juridique_attente,
)


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    precedents = precedents or []
    if not OUTILS:
        return []

    # Contexte NEUF à chaque contrôle : `correction_renvois` y écrit, et l'audit
    # ne conserve rien de ce qu'il trouve. Voir la docstring du module.
    anomalies: list[Anomalie] = []
    for outil in OUTILS:
        try:
            problemes = outil.executer(vers_contexte_validation(contexte), list(anomalies))
        except Exception:  # noqa: BLE001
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
    """Ce que C-08 ne couvre pas, et qu'il faut dire.

    Deux cas, tous deux réels :

    - `controle_juridique_attente` n'a aucun moyen de fonctionner sur l'audit,
      parce que son information est un fait de session ;
    - `correction_renvois` a besoin des numéros LOGIQUES d'articles. Le pacte n'en
      a pas, et il ne peut donc pas vérifier les renvois.
    """
    parties: list[str] = []

    if not CONTROLE_JURIDIQUE_REPRODUCTIBLE:
        parties.append(
            "Les champs qui attendent une décision de droit (un seuil dépendant d'un "
            "texte que le code ne peut pas trancher) ne sont pas vérifiables ici : "
            "l'information qui les marque est un fait de session de rédaction, et "
            "l'instantané figé ne la contient pas."
        )

    if not any(bloc.article_reference for bloc in contexte.blocs):
        parties.append(
            "Ce document ne porte pas de numérotation d'articles : les renvois "
            "« conformément à l'article N » n'ont pas pu être vérifiés."
        )

    return " ".join(parties) if parties else None


# Le marqueur `controle_juridique_en_attente` est écrit dans la session de
# rédaction, jamais dans l'instantané figé. Constante pour que ce soit une
# décision lue et non un oubli.
CONTROLE_JURIDIQUE_REPRODUCTIBLE = False
