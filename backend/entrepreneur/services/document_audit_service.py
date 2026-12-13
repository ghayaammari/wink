"""Service d'audit : déclenche, exécute, lit. Le service 1.1.17, phase 3.

## Ce que ce service ne fait pas

Il ne **décide** rien. Il ne choisit pas les contrôles, ne juge pas une
anomalie, n'en fabrique aucune. Il appelle l'agent, qui est entièrement
déterministe, et il range le résultat.

## Le cycle de vie, et pourquoi il est ainsi

| Étape | Table | Statut |
|---|---|---|
| `lancer_audit()` | crée la ligne | `en_cours` |
| `executer_audit()`, 1ᵉʳ temps | écrit les anomalies des contrôles rapides | `en_cours` si des contrôles LLM suivent |
| `executer_audit()`, 2ᵉ temps | ajoute les anomalies LLM sur **la même ligne** | `termine` / `partiel` |
| `lire_audit()` | lit | — |

## Pourquoi deux temps (spec 1.6 et 4.4)

Les contrôles rapides (INT/OBS) sont prêts en quelques millisecondes ; les contrôles
LLM (C-01) prennent plusieurs minutes. Les résultats rapides sont enregistrés et
visibles **avant** le début des appels LLM, au lieu de faire attendre tout le monde.
Le rapport reste `en_cours` entre les deux : un `termine` à ce stade annoncerait
« tout a été vérifié » alors que la moitié du travail n'a pas eu lieu.

## Un job interrompu ne reste pas `en_cours` pour toujours

Le job tourne dans une `BackgroundTasks` : un redémarrage du serveur le perd
silencieusement. Un rapport `en_cours` depuis plus de `DELAI_MAX_EN_COURS` est donc
clos à la lecture (`partiel` si le 1ᵉʳ temps a eu lieu, `echec` sinon) :
**dette technique assumée** — le bon outil serait un vrai worker (file de tâches)
avec reprise ; ceci borne seulement le dommage pour l'utilisateur.

`en_cours` existe pour que l'écran puisse afficher une barre de progression
**sans confondre un rapport qui n'a pas encore fini avec un rapport sans
anomalie**. Une ligne créée et jamais mise à jour doit se lire comme « on
travaille », pas comme « tout va bien » — c'est la règle du chantier appliquée
à l'affichage.

## Chaque clic crée un rapport, aucun n'est écrasé

Relancer sur la même version crée une **nouvelle ligne** `document_audits` : la
raison la plus fréquente de relancer est qu'on vient de corriger son projet, et
l'ancien rapport reste alors consultable pour voir ce qui a changé (spec 1-P.3).
Le rapport « courant » d'une version est le plus récent.

## Le job a sa propre session

`executer_audit()` tourne dans une `BackgroundTasks`, donc après la fin de la
requête : la session de la requête est fermée. Il ouvre la sienne, et il la
ferme dans un `finally` — une session oubliée ici tient une connexion du pool
jusqu'au redémarrage du serveur.

## L'audit ne modifie jamais un document

Rien ici n'écrit dans `documents` ni dans `document_versions`. Le seul effet de
bord est la création du rapport. La correction, c'est une autre phase.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from agents.document_audit_agent.document_audit_agent import (
    a_des_controles_llm,
    auditer,
    auditer_llm,
    controles_llm,
)
from agents.document_audit_agent.rapport import (
    PERIMETRE_NON_EFFECTUE,
    Perimetre,
    RapportAudit,
)
from backend.entrepreneur.models.document_audit import (
    STATUT_ECHEC,
    STATUT_EN_COURS,
    STATUT_PARTIEL,
    DocumentAudit,
)
from backend.entrepreneur.models.document_audit_anomalie import DocumentAuditAnomalie
from backend.entrepreneur.models.document_version import DocumentVersion
from backend.entrepreneur.services.document_audit_cache_service import CacheJugementsDB
from backend.entrepreneur.services.document_audit_context_service import charger_contexte
from backend.entrepreneur.services.document_audit_llm_service import fabriquer_appel_llm
from backend.entrepreneur.services.document_audit_progression_service import (
    SuiviProgression,
    cloturer,
    etapes_initiales,
)
from backend.entrepreneur.services.document_instance_service import charger_instance
from backend.entrepreneur.services.document_vault_service import DocumentNotFoundError
from backend.entrepreneur.services.project_service import get_owned_project
from backend.shared.models.user import User

logger = logging.getLogger(__name__)

DELAI_MAX_EN_COURS = timedelta(minutes=20)
"""Pour un ancien rapport, sans signe de vie (`mis_a_jour_le` vide) : au-delà de ce
délai depuis le début, il est considéré interrompu. Marge large : un audit LLM de
statuts mesuré dure 2 à 3 minutes, plus les reprises sur limite de débit (jusqu'à
165 s par appel)."""

DELAI_SANS_SIGNE_DE_VIE = timedelta(minutes=5)
"""Pour un rapport qui écrit des signes de vie (fin de chaque étape/lot) : sans nouvelle
depuis ce délai, il est considéré interrompu. Plus juste qu'un délai global : un gros
document est légitimement long, un serveur redémarré ne donne plus aucune nouvelle. Une
pause annoncée (`en_pause_jusqua`) repousse l'échéance d'autant."""


class DocumentAuditError(Exception):
    """Erreur métier de l'audit de document (service 1.1.17)."""


def types_analysables() -> list[str]:
    """Les types de document pour lesquels l'agent a des contrôles.

    Lu dans `CONTROLES_PAR_DOCUMENT`, donc **une seule source de vérité** : si
    un contrôle est ajouté pour un type, le bouton apparaît tout seul, et s'il
    est retiré, le bouton disparaît.

    Sans cela, le coffre-fort propose « Analyser » sur une présentation de
    projet — un type que l'audit ne couvre pas — et l'utilisateur tombe sur un
    « document non analysable » ou un « aucun contrôle défini ». C'est un
    cul-de-sac, pas une information.
    """
    from agents.document_audit_agent.document_audit_agent import (
        CONTROLES_PAR_DOCUMENT,
    )

    return sorted(
        type_doc
        for type_doc, controles in CONTROLES_PAR_DOCUMENT.items()
        if controles
    )


# ------------------------------------------------------------------ l'écriture


def lancer_audit(
    db: Session, user: User, project_id: uuid.UUID, document_id: uuid.UUID
) -> DocumentAudit:
    """Crée le rapport et renvoie l'id à traiter. Ne fait **pas** le travail.

    L'audit est-il déclenché ici ou dans le background task ? Ici, volontairement :
    une ligne `en_cours` doit exister **avant** que la tâche ne démarre, sinon
    l'écran ne peut pas distinguer « pas encore commencé » de « pas demandé ».
    """
    project = get_owned_project(db, user, project_id)
    version, document_type = _version_courante(db, project.id, document_id)
    return _nouveau_rapport(db, version, document_type)


def _version_courante(
    db: Session, project_id, document_id: uuid.UUID
) -> tuple[DocumentVersion, str]:
    """La version courante du document, et son type.

    Le type est renvoyé avec, et non relu : il n'existe que sur `documents`.
    Le renvoyer évite à chaque appelant de refaire la jointure — et surtout évite
    d'oublier de le faire, ce qui se verrait par un rapport dont le
    `document_type` est vide.
    """
    from backend.entrepreneur.models.document import Document

    ligne = (
        db.query(DocumentVersion, Document.document_type)
        .join(Document, Document.current_version_id == DocumentVersion.id)
        .filter(Document.project_id == project_id, Document.id == document_id)
        .first()
    )
    if ligne is None:
        raise DocumentNotFoundError("Document introuvable ou sans version courante.")
    return ligne[0], ligne[1]


def _nouveau_rapport(db: Session, version: DocumentVersion, document_type: str) -> DocumentAudit:
    """Crée un rapport vide `en_cours`. Les rapports précédents de cette version
    sont conservés : l'historique est consultable, rien n'est écrasé."""
    rapport = DocumentAudit(
        document_version_id=version.id,
        document_type=document_type,
        statut=STATUT_EN_COURS,
        perimetre=[],
        compteurs={},
        etapes=etapes_initiales(document_type),
        mis_a_jour_le=datetime.now(timezone.utc),
    )
    db.add(rapport)
    db.commit()
    db.refresh(rapport)
    return rapport


# ----------------------------------------------------------------- l'execution


def executer_audit(audit_id) -> None:
    """Le travail de fond. Ne leve jamais : une exception ici tuerait le job
    et laisserait un rapport `en_cours` pour toujours, ce qui se lit « on
    travaille » alors que plus personne ne travaille. Toute erreur devient un
    statut, avec son message.

    Ouvre sa propre session : la session de la requête HTTP est déjà fermée.
    """
    from backend.shared.database import SessionLocal

    db = SessionLocal()
    try:
        rapport_db = db.query(DocumentAudit).filter(DocumentAudit.id == audit_id).first()
        if rapport_db is None:
            logger.warning("Audit %s introuvable au moment de l'execution", audit_id)
            return
        _executer(db, rapport_db)
        db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("Audit %s en echec", audit_id)
        db.rollback()
        _marquer_echec(db, audit_id)
    finally:
        db.close()


def _marquer_echec(db: Session, audit_id) -> None:
    rapport = db.query(DocumentAudit).filter(DocumentAudit.id == audit_id).first()
    if rapport is None:
        return
    if rapport.statut == STATUT_EN_COURS and rapport.perimetre:
        # Le 1ᵉʳ temps a eu lieu et reste exact : on ne l'efface pas parce que le
        # 2ᵉ temps a échoué. Seuls les contrôles LLM sont déclarés non effectués.
        _declarer_llm_non_effectue(
            rapport, "L'analyse a été interrompue par une erreur interne avant la fin."
        )
        db.commit()
        return
    rapport.statut = STATUT_ECHEC
    rapport.message_statut = (
        "L'analyse n'a pas pu être réalisée. Les vérifications n'ont pas eu lieu : "
        "ce document n'est pas analysé, il n'est pas conforme."
    )
    cloturer(rapport)
    db.commit()


def _executer(db: Session, rapport_db: DocumentAudit) -> None:
    version = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.id == rapport_db.document_version_id)
        .first()
    )
    if version is None:
        raise DocumentAuditError("Version de document introuvable.")

    instance = charger_instance(db, version.id)
    if not instance.analysable:
        # Un fichier illisible n'est pas un document conforme : c'est un
        # document qu'on n'a pas pu regarder, et la différence se voit à l'écran.
        rapport_db.statut = STATUT_ECHEC
        rapport_db.message_statut = f"Document non analysable : {instance.bloquant}"
        rapport_db.perimetre = []
        rapport_db.compteurs = {"bloquant": 0, "important": 0, "mineur": 0, "total": 0}
        cloturer(rapport_db)
        return

    contexte = charger_contexte(db, instance)
    avec_llm = a_des_controles_llm(contexte.document_type)

    def ecrire_anomalies_llm(anomalies: list) -> None:
        for anomalie in anomalies:
            db.add(_ligne(db, rapport_db.id, anomalie))
        db.flush()

    suivi = SuiviProgression(db, rapport_db, ecrire_anomalies_llm)
    suivi.lecture_terminee()

    # 1ᵉʳ temps : contrôles rapides. Si des contrôles LLM suivent, le rapport reste
    # `en_cours` et on le commit tout de suite : l'utilisateur voit ces résultats
    # sans attendre les appels au modèle.
    rapport: RapportAudit = auditer(contexte, finaliser=not avec_llm)
    lignes_rapides = _ecrire(db, rapport_db, rapport)
    suivi.controles_rapides_termines(len(rapport.anomalies))
    if not avec_llm:
        return
    db.commit()

    # 2ᵉ temps : contrôles LLM sur le MÊME rapport. Le cache en base conserve chaque
    # réponse dès qu'elle arrive (reproductibilité 1-P.1, et reprise après coupure).
    contexte.cache_llm = CacheJugementsDB(db)
    def fabrique(nom: str):
        # `fabriquer_appel_llm` est cherchée à l'appel (pas capturée) : elle reste
        # remplaçable dans les tests. La pause « toutes les clés en limite » remonte au suivi.
        return fabriquer_appel_llm(nom, signaler_attente=suivi.attente)

    nouvelles = auditer_llm(contexte, rapport, fabrique, suivi=suivi)
    # Les anomalies LLM sont déjà en base, écrites à la fin de chaque contrôle : on
    # n'ajoute ici que celles qu'un suivi défaillant n'aurait pas pu écrire.
    restantes = [a for a in nouvelles if not suivi.deja_ecrite(a)]
    _ecrire_complement(db, rapport_db, rapport, restantes, lignes_rapides)


def _ecrire_complement(
    db: Session,
    rapport_db: DocumentAudit,
    rapport: RapportAudit,
    nouvelles: list,
    lignes_rapides: list | None = None,
) -> None:
    """2ᵉ temps : met à jour LA MÊME ligne (jamais une nouvelle) et ajoute seulement
    les anomalies LLM. Le périmètre est réécrit en entier depuis le rapport en
    mémoire, qui fait foi : il contient déjà les contrôles rapides du 1ᵉʳ temps."""
    rapport_db.statut = rapport.statut
    rapport_db.perimetre = [p.to_dict() for p in rapport.perimetre]
    rapport_db.compteurs = rapport.compteurs()
    rapport_db.duree_ms = rapport.duree_ms
    rapport_db.message_statut = _message_statut(rapport)
    rapport_db.en_pause_jusqua = None
    rapport_db.mis_a_jour_le = datetime.now(timezone.utc)
    for anomalie in nouvelles:
        db.add(_ligne(db, rapport_db.id, anomalie))
    # Spec 4.B : les anomalies rapides sont deja en base depuis le 1er temps ; leur
    # explication, produite maintenant, est ajoutee sur LA MEME ligne (jamais une nouvelle).
    for anomalie, ligne in lignes_rapides or []:
        if anomalie.explication:
            ligne.explication = anomalie.explication
    db.flush()


def _declarer_llm_non_effectue(rapport_db: DocumentAudit, motif: str) -> None:
    """Clôt un rapport dont le 2ᵉ temps n'a pas abouti : les contrôles LLM absents du
    périmètre y entrent `non_effectue` avec le motif, le rapport passe `partiel`.
    Ce qui n'a pas été vérifié doit être visible, jamais disparaître."""
    presents = {p.get("code_controle") for p in rapport_db.perimetre or []}
    ajoutes = [
        Perimetre(
            code_controle=c.CODE_CONTROLE, libelle=c.LIBELLE,
            statut=PERIMETRE_NON_EFFECTUE, detail=motif,
        ).to_dict()
        for c in controles_llm(rapport_db.document_type)
        if c.CODE_CONTROLE not in presents
    ]
    rapport_db.perimetre = [*(rapport_db.perimetre or []), *ajoutes]
    cloturer(rapport_db)
    rapport_db.statut = STATUT_PARTIEL
    rapport_db.message_statut = (
        f"{len(ajoutes)} vérification(s) n'ont pas pu être faites. "
        f"Le rapport ne porte que sur ce qui a été vérifié. {motif}"
    )


def _echeance(rapport: DocumentAudit) -> datetime:
    """Quand un rapport `en_cours` est considéré interrompu s'il n'a pas avancé.

    Avec signe de vie : dernier signe (ou fin de la pause annoncée, si plus tardive)
    + `DELAI_SANS_SIGNE_DE_VIE`. Sans (ancien rapport) : début + `DELAI_MAX_EN_COURS`."""
    if rapport.mis_a_jour_le is None:
        return rapport.analyse_le + DELAI_MAX_EN_COURS
    reference = max(rapport.mis_a_jour_le, rapport.en_pause_jusqua or rapport.mis_a_jour_le)
    return reference + DELAI_SANS_SIGNE_DE_VIE


def _expirer_si_bloque(db: Session, rapport: DocumentAudit | None) -> None:
    """Clôt un rapport `en_cours` depuis plus de `DELAI_MAX_EN_COURS`.

    Appelée à la lecture : sans worker ni tâche planifiée, c'est le seul moment où
    quelqu'un regarde. Idempotente. Si le job finit malgré tout, son écriture finale
    (`_ecrire_complement`) réécrit le périmètre depuis le rapport en mémoire et
    corrige donc cette clôture."""
    if rapport is None or rapport.statut != STATUT_EN_COURS:
        return
    if datetime.now(timezone.utc) <= _echeance(rapport):
        return
    motif = "L'analyse a été interrompue avant la fin (délai dépassé)."
    if rapport.perimetre:
        _declarer_llm_non_effectue(rapport, motif)
    else:
        rapport.statut = STATUT_ECHEC
        rapport.message_statut = (
            f"{motif} Les vérifications n'ont pas eu lieu : ce document n'est pas analysé, "
            "il n'est pas conforme."
        )
        cloturer(rapport)
    db.commit()


def _ecrire(
    db: Session, rapport_db: DocumentAudit, rapport: RapportAudit
) -> list[tuple]:
    """Ecrit le rapport. Renvoie les couples `(anomalie en memoire, ligne en base)` :
    le 2e temps en a besoin pour ajouter l'explication (4.B) sur la ligne deja ecrite."""
    rapport_db.document_type = rapport.document_type
    rapport_db.statut = rapport.statut
    rapport_db.perimetre = [p.to_dict() for p in rapport.perimetre]
    # `compteurs` est recalculé depuis les anomalies, jamais saisi : voir la
    # docstring du modèle. Un compteur divergent afficherait un total faux.
    rapport_db.compteurs = rapport.compteurs()
    rapport_db.analyse_le = rapport.analyse_le
    rapport_db.duree_ms = rapport.duree_ms
    rapport_db.message_statut = _message_statut(rapport)
    rapport_db.mis_a_jour_le = datetime.now(timezone.utc)

    lignes = []
    for anomalie in rapport.anomalies:
        ligne = _ligne(db, rapport_db.id, anomalie)
        db.add(ligne)
        lignes.append((anomalie, ligne))
    db.flush()
    return lignes


def _message_statut(rapport: RapportAudit) -> str | None:
    """Le message quand le rapport n'est pas `termine`. `None` sinon — pas une
    chaîne vide : `NULL` veut dire « rien à signaler », et c'est vérifiable."""
    non_effectues = rapport.controles_non_effectues
    partiels = rapport.controles_partiels
    if rapport.statut == "termine" or not (non_effectues or partiels):
        return None
    morceaux: list[str] = []
    if non_effectues:
        details = " ; ".join(
            f"{p.libelle} — {p.detail or 'non effectué'}" for p in non_effectues[:3]
        )
        reste = len(non_effectues) - 3
        morceaux.append(
            f"{len(non_effectues)} vérification(s) n'ont pas pu être faites. "
            f"Le rapport ne porte que sur ce qui a été vérifié. {details}"
            + (f" (+{reste} autre(s))" if reste > 0 else "")
        )
    if partiels:
        # Spec 1-P.2 : les blocs sont les mêmes pour tous les contrôles partiels,
        # on les cite une fois.
        blocs = partiels[0].blocs_non_verifies
        morceaux.append(
            f"{len(blocs)} partie(s) du document n'ont pas pu être localisées dans le PDF "
            f"et n'ont donc été vérifiées par aucun contrôle : {' ; '.join(blocs[:6])}"
            + (" …" if len(blocs) > 6 else "")
            + "."
        )
    return " ".join(morceaux)


def _ligne(db: Session, audit_id, anomalie) -> DocumentAuditAnomalie:
    """Un `Anomalie` de l'agent -> une ligne de `document_audit_anomalies`.

    Chaque champ est copié À LA MAIN : un champ oublié ici donne une colonne vide, sans
    erreur. `test_ligne_anomalie` compare les deux listes et échoue si un champ manque."""
    return DocumentAuditAnomalie(
        audit_id=audit_id,
        code=anomalie.code,
        code_controle=anomalie.code_controle,
        famille=anomalie.famille,
        cible_type=anomalie.cible_type,
        cible=anomalie.cible,
        cible_libelle=anomalie.cible_libelle,
        cibles_additionnelles=anomalie.cibles_additionnelles or None,
        gravite=anomalie.gravite,
        message_court=anomalie.message_court,
        message=anomalie.message,
        champ=anomalie.champ,
        valeur_actuelle=anomalie.valeur_actuelle,
        valeur_vivante=anomalie.valeur_vivante,
        qui_intervient=anomalie.qui_intervient,
        regle_resolution=anomalie.regle_resolution,
        base_legale=anomalie.base_legale,
        correction_proposee=anomalie.correction_proposee,
        reformulation_proposee=anomalie.reformulation_proposee,
        valeur_a_appliquer=anomalie.valeur_a_appliquer,
        source=anomalie.source,
        confiance=anomalie.confiance,
        incertitude=anomalie.incertitude,
        notes=list(anomalie.notes) or None,
        explication=anomalie.explication,
    )


# -------------------------------------------------------------------- la lecture


def lire_audit(
    db: Session, user: User, project_id: uuid.UUID, document_id: uuid.UUID
) -> tuple[DocumentAudit, list[DocumentAuditAnomalie]]:
    """Le rapport de la version courante, et ses anomalies.

    Le rapport est sur la **version**, pas sur le document : régénérer le
    document crée une v2, donc un rapport distinct, et celui de la v1 reste
    consultable. Un rapport attaché au document perdrait cet historique au
    premier renouvellement.
    """
    project = get_owned_project(db, user, project_id)
    version, _type_doc = _version_courante(db, project.id, document_id)
    rapport = _dernier_rapport(db, version.id)
    if rapport is None:
        return None, []
    _expirer_si_bloque(db, rapport)
    anomalies = _anomalies_ordonnees(db, rapport.id)
    return rapport, anomalies


def lire_audit_par_id(
    db: Session, user: User, project_id: uuid.UUID, document_id: uuid.UUID,
    audit_id: uuid.UUID,
) -> tuple[DocumentAudit | None, list[DocumentAuditAnomalie]]:
    """Une analyse PRÉCISE, par son identifiant. Une version de document peut avoir plusieurs
    analyses (chaque clic sur « Analyser » en crée une, 1-P.3) : désigner une analyse par sa
    version renverrait toujours la plus récente. Le projet ET le document sont vérifiés dans la
    même requête : un identifiant d'un autre document ou d'un autre projet n'existe pas ici
    (`None`, jamais une fuite)."""
    from backend.entrepreneur.models.document import Document

    project = get_owned_project(db, user, project_id)
    rapport = (
        db.query(DocumentAudit)
        .join(DocumentVersion, DocumentAudit.document_version_id == DocumentVersion.id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .filter(
            Document.project_id == project.id,
            Document.id == document_id,
            DocumentAudit.id == audit_id,
        )
        .first()
    )
    if rapport is None:
        return None, []
    _expirer_si_bloque(db, rapport)
    return rapport, _anomalies_ordonnees(db, rapport.id)


def nom_fichier_du_rapport(db: Session, rapport: DocumentAudit) -> str | None:
    """Le nom du fichier analysé (`original_filename` de la version), pour que l'écran et le PDF disent
    de QUEL document ils parlent. Une requête par rapport lu, pas par anomalie. `None` si la version a
    disparu : l'affichage retombe alors sur le type du document, jamais sur une ligne vide."""
    return (
        db.query(DocumentVersion.original_filename)
        .filter(DocumentVersion.id == rapport.document_version_id)
        .scalar()
    )


def lister_audits(
    db: Session, user: User, project_id: uuid.UUID, document_id: uuid.UUID
) -> list[DocumentAudit]:
    """Tous les rapports d'un document, du plus récent au plus ancien.

    Volontairement sans les anomalies : c'est une liste de contexte (l'écran
    « historique » n'a pas besoin du détail de chaque analyse), et charger 40
    anomalies par version pour les résumer ensuite serait le défaut classique
    du N+1 déguisé.
    """
    from backend.entrepreneur.models.document import Document

    project = get_owned_project(db, user, project_id)
    lignes = (
        db.query(DocumentAudit)
        .join(DocumentVersion, DocumentAudit.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .filter(Document.project_id == project.id, Document.id == document_id)
        .order_by(DocumentAudit.analyse_le.desc())
        .all()
    )
    for ligne in lignes:
        _expirer_si_bloque(db, ligne)
    return lignes


def derniers_audits_du_projet(
    db: Session, user: User, project_id: uuid.UUID
) -> list[tuple[uuid.UUID, DocumentAudit]]:
    """La dernière analyse de chaque document du projet, en UNE requête : `(document_id, rapport)`.

    Sert au coffre-fort (bouton « Analyser » / « Analyse en cours · n/5 » / « Voir l'analyse »).
    Une requête par document (N appels à `lister_audits`) serait un N+1 depuis le navigateur ;
    `DISTINCT ON` garde le plus récent de chaque document. Sans les anomalies, comme `lister_audits`.
    Un document jamais analysé n'apparaît pas."""
    from backend.entrepreneur.models.document import Document

    project = get_owned_project(db, user, project_id)
    lignes = (
        db.query(Document.id, DocumentAudit)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .join(DocumentAudit, DocumentAudit.document_version_id == DocumentVersion.id)
        .filter(Document.project_id == project.id)
        .distinct(Document.id)
        .order_by(Document.id, DocumentAudit.analyse_le.desc())
        .all()
    )
    for _document_id, rapport in lignes:
        _expirer_si_bloque(db, rapport)
    return [(document_id, rapport) for document_id, rapport in lignes]


def _dernier_rapport(db: Session, version_id) -> DocumentAudit | None:
    """Le rapport le plus récent d'une version. Une version peut en avoir
    plusieurs : sans tri explicite, `.first()` en renverrait un au hasard."""
    return (
        db.query(DocumentAudit)
        .filter(DocumentAudit.document_version_id == version_id)
        .order_by(DocumentAudit.analyse_le.desc())
        .first()
    )


# Les graves d'abord, et dans l'ordre : c'est l'ordre de lecture d'un humain.
_GRAVITES = {"bloquant": 0, "important": 1, "mineur": 2}


def _anomalies_ordonnees(db: Session, audit_id) -> list[DocumentAuditAnomalie]:
    lignes = (
        db.query(DocumentAuditAnomalie)
        .filter(DocumentAuditAnomalie.audit_id == audit_id)
        .all()
    )
    return sorted(
        lignes,
        key=lambda a: (_GRAVITES.get(a.gravite, 9), a.code_controle, a.code),
    )
