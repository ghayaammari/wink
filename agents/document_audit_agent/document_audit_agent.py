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

## Deux temps : contrôles rapides, puis contrôles LLM

Les contrôles déterministes (INT/OBS) tournent en quelques millisecondes ;
les contrôles LLM (LEG, C-01 ; INT-3 plus tard) prennent plusieurs minutes. Les
mélanger dans une boucle unique ferait attendre l'utilisateur sur des résultats
déjà connus (spec 1.6, 4.4). L'agent expose donc deux fonctions :

- `auditer(contexte, finaliser=...)` : les contrôles rapides, sur un rapport neuf ;
- `auditer_llm(contexte, rapport, ...)` : les contrôles LLM, **sur le même rapport**,
  puis clôture. Lancée par le job d'arrière-plan du backend, après que le premier
  temps a été enregistré.

L'agent ne décide ni du fil d'exécution ni de la persistance : il ne lit pas la base
et n'importe aucun client réseau (le client LLM est injecté, voir `ContexteAudit`).

## L'agent ne lit jamais la base

`ContexteAudit` est construit par le backend
(`backend/entrepreneur/services/document_audit_context_service.py`). Chaque
contrôle est donc testable avec un contexte fabriqué à la main, sans base et
sans appel LLM.
"""
from __future__ import annotations

import logging
import time
from typing import Callable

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
from agents.document_audit_agent.llm_commun import ReponseLLMInvalide
from agents.document_audit_agent.suivi import SuiviAudit, signaler
from agents.document_audit_agent.tools import explication_anomalies, journal_completude_structurelle
from agents.document_audit_agent.tools import (
    coherence_associes,
    coherence_capital,
    coherence_criteres,
    coherence_dirigeants,
    coherence_identite,
    coherence_sections,
    coherence_valeurs,
    completude_obligations,
    contradictions_clauses,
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
        # Pas de `coherence_dirigeants` : le pacte ne porte pas les mandats
        # (`company_officers`) — le contrôler produirait de faux signalements.
        coherence_valeurs,
        coherence_criteres,
    ],
}

# Les controles LLM, executes APRES les precedents par `auditer_llm`. Meme regle :
# ordre fixe, jamais choisi par un modele. Le pacte n'en a aucun, structurellement
# (spec Q1-bis : aucune obligation legale de contenu).
CONTROLES_LLM_PAR_DOCUMENT: dict[str, list] = {
    "statuts": [completude_obligations, contradictions_clauses],
    "pacte_fondateurs": [],
}


def controles_llm(document_type: str) -> list:
    """Les controles LLM d'un type de document (liste vide si aucun)."""
    return CONTROLES_LLM_PAR_DOCUMENT.get(document_type, [])


def a_des_controles_llm(document_type: str) -> bool:
    return bool(controles_llm(document_type))


# --- 1-P.2 : un bloc non localise dans le PDF n'est jamais « sans anomalie » ---------

MAX_BLOCS_CITES = 6
"""Au-dela, le detail dit « … » : la liste complete reste dans `blocs_non_verifies`."""


def blocs_non_localises(contexte: ContexteAudit) -> list[str]:
    """Les libelles des blocs que l'extraction n'a pas retrouves dans le PDF.

    Regle 1-P.2, appliquee UNE SEULE FOIS ici plutot que dans chacun des tools : un
    bloc `trouve_dans_pdf=False` n'a pas de texte (`texte=""`). Un controle qui le
    traverse ne voit rien, donc ne signale rien, et le rapport aurait l'air de dire
    « verifie, rien a signaler » pour un article qui n'a jamais ete lu. On le DIT.

    Tolerant : un bloc sans l'attribut (contexte fabrique a la main, tests) compte
    comme localise -- l'absence d'information n'est pas une preuve d'absence.
    """
    blocs = getattr(contexte.instance, "blocs", None) or []
    return [
        (getattr(b, "libelle", None) or getattr(b, "titre", None) or f"bloc {getattr(b, 'ordre', '?')}")
        for b in blocs
        if getattr(b, "trouve_dans_pdf", True) is False
    ]


def _detail_avec_blocs(detail: str | None, non_localises: list[str]) -> str | None:
    """Ajoute au detail d'un controle effectue la mention des blocs non verifies."""
    if not non_localises:
        return detail
    cites = " ; ".join(non_localises[:MAX_BLOCS_CITES])
    if len(non_localises) > MAX_BLOCS_CITES:
        cites += " …"
    mention = (
        f"Non vérifié sur {len(non_localises)} partie(s) du document introuvable(s) "
        f"dans le PDF : {cites}."
    )
    return f"{detail} {mention}" if detail else mention


def auditer(contexte: ContexteAudit, *, finaliser: bool = True) -> RapportAudit:
    """Lance les controles RAPIDES (deterministes) du document et renvoie le rapport.

    `finaliser=False` : le rapport reste `en_cours`. A utiliser quand des controles
    LLM vont suivre (`auditer_llm`) : un rapport clos `termine` avant eux
    annoncerait « tout a ete verifie » alors que la moitie du travail n'a pas eu lieu.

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
    non_localises = blocs_non_localises(contexte)
    if non_localises:
        logger.warning(
            "Audit %s : %d bloc(s) non localise(s) dans le PDF -- controles declares partiels",
            contexte.document_version_id, len(non_localises),
        )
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
                detail=_detail_avec_blocs(detail, non_localises),
                blocs_non_verifies=list(non_localises),
            )
        )

    # Journal interne (spec 1-P.4) : un log INFO pour l'equipe, jamais dans le rapport.
    journal_completude_structurelle.journaliser(contexte)

    rapport.duree_ms = round((time.perf_counter() - debut_global) * 1000)
    rapport.anomalies = _dedupliquer(rapport.anomalies)
    if finaliser:
        rapport.finaliser()
    return rapport


def auditer_llm(
    contexte: ContexteAudit,
    rapport: RapportAudit,
    fabrique_appel: Callable[[str], Callable[[str, str], str]] | None = None,
    suivi: SuiviAudit | None = None,
) -> list[Anomalie]:
    """Lance les controles LLM sur `rapport`, puis le clot. Renvoie les anomalies AJOUTEES.

    `fabrique_appel(nom_du_controle) -> appel_llm` est INJECTEE par le backend : chaque
    controle a sa propre configuration de modele (`llm_config.yaml`), et l'agent ne
    connait ni Groq ni le reseau. `None` : on utilise `contexte.appel_llm` tel quel
    (tests, ou un seul client pour tout).

    Contrat d'un controle LLM : `note_perimetre(contexte)` non `None` signifie qu'il
    NE PEUT PAS tourner (pas d'obligations, pas de modele) — il est alors declare
    `non_effectue` avec ce motif, jamais `sans_anomalie`. Pour les controles rapides,
    la meme note est un simple detail ; ici elle ferait passer « rien verifie »
    pour « rien trouve », exactement le faux silence a eviter.

    Ne leve jamais : un controle en echec devient `non_effectue`, avec un motif
    lisible par l'utilisateur (jamais le texte brut de l'erreur du fournisseur, qui
    peut contenir des identifiants de compte) ; le detail technique va dans les logs.
    """
    debut_global = time.perf_counter()
    nouvelles: list[Anomalie] = []
    non_localises = blocs_non_localises(contexte)
    for controle in controles_llm(contexte.document_type):
        debut = time.perf_counter()
        code = controle.CODE_CONTROLE
        signaler(suivi, "controle_demarre", code)
        contexte.signaler_avancement = (
            (lambda fait, total, code=code: suivi.avancement(code, fait, total))
            if suivi is not None
            else None
        )

        def ajouter(statut: str, detail: str | None = None, trouves: list[Anomalie] | None = None):
            trouves = trouves or []
            nouvelles.extend(trouves)
            rapport.anomalies.extend(trouves)
            # Un controle non effectue n'a rien verifie du tout : lui attribuer une
            # liste de blocs « non verifies » ferait croire qu'il a couvert le reste.
            partiels = [] if statut == PERIMETRE_NON_EFFECTUE else list(non_localises)
            rapport.perimetre.append(
                Perimetre(
                    code_controle=controle.CODE_CONTROLE,
                    libelle=controle.LIBELLE,
                    statut=statut,
                    nb_anomalies=len(trouves),
                    duree_ms=round((time.perf_counter() - debut) * 1000),
                    detail=_detail_avec_blocs(detail, partiels),
                    blocs_non_verifies=partiels,
                )
            )
            signaler(suivi, "controle_termine", controle.CODE_CONTROLE, rapport, trouves)

        try:
            if fabrique_appel is not None:
                contexte.appel_llm = fabrique_appel(controle.NOM)
            impossible = note_non_verifie(contexte, controle)
            if impossible:
                ajouter(PERIMETRE_NON_EFFECTUE, impossible)
                continue
            trouves = controle.executer(contexte, list(rapport.anomalies))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Controle LLM d'audit %s en echec", controle.NOM)
            ajouter(PERIMETRE_NON_EFFECTUE, detail_echec_llm(exc))
            continue
        ajouter(
            PERIMETRE_AVEC_ANOMALIES if trouves else PERIMETRE_SANS_ANOMALIE,
            contexte.details_controles.get(controle.CODE_CONTROLE),
            trouves,
        )

    contexte.signaler_avancement = None
    signaler(suivi, "explications_demarrees")
    _expliquer_anomalies(contexte, rapport, fabrique_appel)
    signaler(suivi, "explications_terminees")

    rapport.duree_ms += round((time.perf_counter() - debut_global) * 1000)
    rapport.finaliser()
    return nouvelles


def _expliquer_anomalies(
    contexte: ContexteAudit,
    rapport: RapportAudit,
    fabrique_appel: Callable[[str], Callable[[str, str], str]] | None,
) -> None:
    """Spec 4.B : complete les anomalies deterministes par « pourquoi c'est un probleme ».

    Ce n'est pas un controle : rien n'entre dans le perimetre, aucune anomalie n'est
    ajoutee, et le statut du rapport n'en depend pas (un constat complet sans son
    explication reste complet). Ne leve jamais ; un echec laisse `explication = None` et
    le `message` d'origine intact."""
    if not any(explication_anomalies.eligible(a) and not a.explication for a in rapport.anomalies):
        return  # rien a expliquer : pas de client LLM cree, pas d'appel
    try:
        if fabrique_appel is not None:
            contexte.appel_llm = fabrique_appel(explication_anomalies.NOM)
    except Exception:  # noqa: BLE001 -- config ou cle absente : pas d'explication, pas d'echec
        logger.exception("Client LLM de l'explication des anomalies indisponible")
        contexte.appel_llm = None
    explication_anomalies.expliquer(contexte, rapport.anomalies)


def detail_echec_llm(exc: Exception) -> str:
    """Le motif d'un controle LLM non effectue, en clair pour l'entrepreneur.

    Pas `str(exc)` : le message d'une limite de debit Groq cite l'organisation et
    les volumes de jetons — un detail interne qui n'a rien a faire dans un rapport.
    """
    if getattr(exc, "status_code", None) == 429:
        return (
            "Limite d'utilisation du modèle de langage atteinte : la vérification n'a pas "
            "eu lieu. Relancez l'analyse plus tard."
        )
    if isinstance(exc, ReponseLLMInvalide):
        return "Le modèle de langage a renvoyé une réponse inexploitable : la vérification n'a pas eu lieu."
    return "Le modèle de langage est indisponible ou a échoué : la vérification n'a pas eu lieu."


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
    "CONTROLES_LLM_PAR_DOCUMENT",
    "CONTROLES_PAR_DOCUMENT",
    "PERIMETRE_EFFECTUE",
    "RAPPORT_ECHEC",
    "RAPPORT_PARTIEL",
    "RAPPORT_TERMINE",
    "a_des_controles_llm",
    "anomalies_de",
    "auditer",
    "auditer_llm",
    "blocs_non_localises",
    "controles_llm",
    "detail_echec_llm",
]
