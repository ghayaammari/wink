"""Point d'entrée de l'agent d'audit : `auditer(contexte) -> RapportAudit`.

## L'ordre des contrôles est fixé par le code, jamais choisi par un modèle

Règle déjà actée dans `document_generation_validation`, et appliquée mot pour
mot : *une vérification doit donner le même résultat à chaque appel ; un LLM
pourrait sauter une vérification sans que personne ne le voie*. Un rapport
d'audit doit être **reproductible** — même document, même profil, mêmes
anomalies — sinon on ne peut pas expliquer à un utilisateur pourquoi un problème
apparaît dans un rapport et pas dans l'autre.

Concrètement : tous les contrôles sont lancés, aucun arrêt au premier problème,
et l'ordre est celui de `CONTROLES_PAR_DOCUMENT`.

## Un contrôle en échec ne disparaît pas

Il devient une entrée de périmètre `non_effectue` **avec son motif**, et le
rapport passe en `partiel`. Le contrat est simple et non négociable : *ce qui
n'a pas été vérifié doit être visible*. C'est l'application de la règle « pas de
verdict » au périmètre : on ne peut pas écrire « document conforme » si un
contrôle n'a pas tourné.

## Un contrôle de moins ne fait pas échouer l'audit

Il est signalé, le rapport continue. L'inverse — bloquer tout le rapport parce
qu'un contrôle a planté — ferait perdre les 11 autres vérifications, qui sont
exactes.

## L'agent ne lit jamais la base

`ContexteAudit` est construit par le backend
(`backend/entrepreneur/services/document_audit_context_service.py`). Chaque
contrôle est donc testable avec un contexte fabriqué à la main, sans base et
sans appel LLM.
"""
from __future__ import annotations

import logging
import time

from agents.document_audit_agent.anomalie import Anomalie
from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_audit_agent.rapport import (
    PERIMETRE_AVEC_ANOMALIES,
    PERIMETRE_EFFECTUE,
    PERIMETRE_NON_EFFECTUE,
    PERIMETRE_SANS_ANOMALIE,
    RAPPORT_ECHEC,
    RAPPORT_PARTIEL,
    RAPPORT_TERMINE,
    Perimetre,
    RapportAudit,
)
from agents.document_audit_agent.tools import (
    coherence_associes,
    coherence_capital,
    coherence_criteres,
    coherence_dirigeants,
    coherence_identite,
    coherence_sections,
    coherence_valeurs,
)

logger = logging.getLogger(__name__)

# La liste des controles. Un document sans entree est « rien a verifier » --
# et c'est un etat legitime (un type de document dont on ne sait rien dire),
# pas un controle qui passe en silence.
#
# L'ordre est FIXE et le meme pour tous les documents d'un type : c'est ce qui
# rend deux audits successifs comparables. Il ne depend ni d'un score, ni d'un
# triage, ni d'un modele.
#
# Les trois controles « profil <-> document » n'ont aucun point de comparaison
# si le projet n'a pas de profil exploitable : ils renverraient alors une liste
# vide, indiscernable d'un dossier conforme. C'est pourquoi le runner signale
# explicitement ce cas dans le perimetre plutot que de laisser croire que tout
# a ete verifie.
CONTROLES_PAR_DOCUMENT: dict[str, list] = {
    "statuts": [
        coherence_sections,
        coherence_capital,
        coherence_identite,
        coherence_associes,
        coherence_dirigeants,
        coherence_valeurs,
        coherence_criteres,
    ],
    "pacte_fondateurs": [
        coherence_sections,
        coherence_capital,
        coherence_identite,
        coherence_associes,
        coherence_dirigeants,
        coherence_valeurs,
        coherence_criteres,
    ],
}


def auditer(contexte: ContexteAudit) -> RapportAudit:
    """Lance les controles du document et renvoie le rapport.

    Ne leve jamais : un controle en echec devient une entree de perimetre. Le
    seul cas ou l'audit ne produit rien est un document non analysable, que le
    backend doit avoir refuse en amont (voir `InstanceDocument.bloquant`).
    """
    rapport = RapportAudit(
        document_version_id=contexte.document_version_id,
        document_type=contexte.document_type,
    )
    controles = CONTROLES_PAR_DOCUMENT.get(contexte.document_type, [])

    if not controles:
        rapport.statut = RAPPORT_TERMINE
        rapport.perimetre = [
            Perimetre(
                code_controle="C-00",
                libelle="Aucun contrôle d'audit",
                statut=PERIMETRE_NON_EFFECTUE,
                detail=(
                    f"Aucun contrôle n'est défini pour le type de document "
                    f"« {contexte.document_type} ». Aucun point n'a été vérifié : "
                    f"ce document n'est pas audité, et non pas conforme."
                ),
            )
        ]
        return rapport

    debut_global = time.perf_counter()
    profil_inexploitable = not _profil_exploitable(contexte)
    for controle in controles:
        debut = time.perf_counter()
        try:
            trouves = controle.executer(contexte, list(rapport.anomalies))
        except Exception as exc:  # noqa: BLE001
            # Un controle en echec ne doit pas arreter les autres : il devient
            # visible, il ne devient pas bloquant.
            logger.exception("Controle d'audit %s en echec", controle.NOM)
            rapport.perimetre.append(
                Perimetre(
                    code_controle=controle.CODE_CONTROLE,
                    libelle=controle.LIBELLE,
                    statut=PERIMETRE_NON_EFFECTUE,
                    detail=f"Erreur interne : {exc}",
                    duree_ms=round((time.perf_counter() - debut) * 1000),
                )
            )
            continue
        rapport.anomalies.extend(trouves)
        # Un controle peut dire ce qu'il n'a PAS su verifier. C'est le mecanisme
        # qui applique « enonce ce que tu n'as pas pu verifier » a un controle
        # qui, sur ce point, ne peut rien faire d'autre que le dire.
        detail = note_non_verifie(contexte, controle)
        if profil_inexploitable and _compare_au_profil(controle):
            detail = (
                "Aucune donnée de profil à comparer : ce contrôle a porté sur le "
                "document seul, pas sur sa cohérence avec le projet."
            )
        rapport.perimetre.append(
            Perimetre(
                code_controle=controle.CODE_CONTROLE,
                libelle=controle.LIBELLE,
                statut=PERIMETRE_AVEC_ANOMALIES if trouves else PERIMETRE_SANS_ANOMALIE,
                nb_anomalies=len(trouves),
                duree_ms=round((time.perf_counter() - debut) * 1000),
                detail=detail,
            )
        )

    rapport.duree_ms = round((time.perf_counter() - debut_global) * 1000)
    rapport.anomalies = _dedupliquer(rapport.anomalies)
    rapport.finaliser()
    return rapport


def _dedupliquer(anomalies: list[Anomalie]) -> list[Anomalie]:
    """Regroupe les anomalies rigoureusement identiques.

    Mesuré sur le coffre-fort : un document dont le capital n'a jamais été
    saisi produit quatre `capital_non_renseigne` de même message, sur des
    sections différentes. L'utilisateur verrait quatre fois la même alerte et
    cela resemble à un bug.

    On ne perd rien : le regroupement porte sur le **code, la valeur ET le
    message**, donc jamais sur deux constats différents, et l'on note
    explicitement les emplacements additionnels. Rien n'est caché - c'est le
    principe appliqué au périmètre, appliqué aussi à la liste.

    ## Le message doit être dans la clé, et c'est mesuré

    La première version groupait sur `(code, valeur_actuelle)` seulement. Sur un
    document dont le PDF imprime 14 placeholders différents - `(capital non
    renseigné)`, `(date de naissance non renseignée)`, ... - les 14 anomalies
    portaient toutes `valeur_actuelle = "Non renseigné"` : elles ont été
    fusionnées en une seule, et **14 constats réels sont devenus 1**.

    Le message est ce que l'utilisateur lit. Deux constats dont le message
    diffère sont deux constats, même quand le code et la valeur coïncident.
    """
    par_cle: dict[tuple[str, str, str], Anomalie] = {}
    emplacements: dict[tuple[str, str, str], list[str]] = {}
    for anomalie in anomalies:
        cle = (
            anomalie.code,
            (anomalie.valeur_actuelle or "").strip(),
            (anomalie.message or "").strip(),
        )
        par_cle.setdefault(cle, anomalie)
        emplacements.setdefault(cle, []).append(
            anomalie.cible_libelle or anomalie.cible or "?"
        )

    resultat: list[Anomalie] = []
    for cle, anomalie in par_cle.items():
        sites = list(dict.fromkeys(emplacements[cle]))
        if len(sites) > 1:
            anomalie.notes = list(anomalie.notes) + [
                f"Constaté à {len(sites)} emplacements : "
                + ", ".join(sites[:4])
                + ("…" if len(sites) > 4 else "")
            ]
        resultat.append(anomalie)
    return resultat


def anomalies_de(contexte: ContexteAudit) -> list[Anomalie]:
    """Raccourci : les anomalies sans le rapport. Pour un diagnostic."""
    rapport = auditer(contexte)
    return rapport.anomalies


# Les controles qui comparent le document a l'etat VIVANT du projet. Ce sont
# les seuls qui perdent leur point de comparaison si le projet n'est pas
# exploitable -- et donc les seuls dont le « 0 anomalie » est trompeur.
CONTROLES_SUR_PROFIL = frozenset(
    {"coherence_capital", "coherence_identite", "coherence_associes", "coherence_dirigeants"}
)


def _compare_au_profil(controle) -> bool:
    return controle.NOM in CONTROLES_SUR_PROFIL


def note_non_verifie(contexte: ContexteAudit, controle) -> str | None:
    """Interroge le controle sur ce qu'il n'a pas pu vérifier, s'il le sait dire.

    Un contrôle peut exposer `note_perimetre(contexte) -> str | None`. C'est
    volontaire et facultatif : la plupart n'ont rien à déclarer, et C-02, lui,
    a un cas qu'il ne peut pas trancher.
    """
    note = getattr(controle, "note_perimetre", None)
    if note is None:
        return None
    try:
        return note(contexte)
    except Exception:  # noqa: BLE001
        # Une note d'impossibilité qui plante ne doit pas faire tomber
        # l'audit : on la perd, et le contrôle reste dans le périmètre.
        logger.exception("Note de perimetre du controle %s en echec", controle.NOM)
        return None


def _profil_exploitable(contexte: ContexteAudit) -> bool:
    """Le projet a-t-il au moins une donnee de reference ?

    Sans elle, les controles « profil <-> document » n'ont rien a opposer au
    document : ils rendent une liste vide, et une liste vide se lit comme
    « tout va bien » alors qu'elle veut dire « rien a comparer ». Le perimetre
    du rapport doit porter cette distinction.
    """
    profil = contexte.profil
    return any(
        valeur is not None and str(valeur).strip()
        for valeur in (
            profil.legal_name,
            profil.legal_form,
            profil.registered_address,
            profil.capital_social,
            profil.nombre_actions,
        )
    ) or bool(profil.associes) or bool(profil.dirigeants)


__all__ = [
    "CONTROLES_PAR_DOCUMENT",
    "PERIMETRE_EFFECTUE",
    "RAPPORT_ECHEC",
    "RAPPORT_PARTIEL",
    "RAPPORT_TERMINE",
    "auditer",
    "anomalies_de",
]
