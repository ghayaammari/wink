"""Service d'audit : déclenche, exécute, lit. Le service 1.1.17, phase 3.

## Ce que ce service ne fait pas

Il ne **décide** rien. Il ne choisit pas les contrôles, ne juge pas une
anomalie, n'en fabrique aucune. Il appelle l'agent, qui est entièrement
déterministe, et il range le résultat.

## Le cycle de vie, et pourquoi il est ainsi

| Étape | Table | Statut |
|---|---|---|
| `lancer_audit()` | crée la ligne | `en_cours` |
| `executer_audit()` | écrit les anomalies | `termine` / `partiel` |
| `lire_audit()` | lit | — |

`en_cours` existe pour que l'écran puisse afficher une barre de progression
**sans confondre un rapport qui n'a pas encore fini avec un rapport sans
anomalie**. Une ligne créée et jamais mise à jour doit se lire comme « on
travaille », pas comme « tout va bien » — c'est la règle du chantier appliquée
à l'affichage.

## Un rapport par version, jamais empilé

`uq_document_audits_version` l'interdit en base. Relancer supprime l'ancien
et ses anomalies, puis repart de zéro : c'est le comportement utile, parce que
la raison la plus fréquente de relancer est qu'on **vient de corriger son
projet** et qu'on veut savoir si le rapport suit.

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
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from agents.document_audit_agent.document_audit_agent import auditer
from agents.document_audit_agent.rapport import RapportAudit
from backend.entrepreneur.models.document_audit import (
    STATUT_ECHEC,
    STATUT_EN_COURS,
    DocumentAudit,
)
from backend.entrepreneur.models.document_audit_anomalie import DocumentAuditAnomalie
from backend.entrepreneur.models.document_version import DocumentVersion
from backend.entrepreneur.services.document_audit_context_service import charger_contexte
from backend.entrepreneur.services.document_instance_service import charger_instance
from backend.entrepreneur.services.document_vault_service import DocumentNotFoundError
from backend.entrepreneur.services.project_service import get_owned_project
from backend.shared.models.user import User

logger = logging.getLogger(__name__)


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
    return _remplacer(db, version, document_type)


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


def _remplacer(db: Session, version: DocumentVersion, document_type: str) -> DocumentAudit:
    """Repart de zéro : un rapport, jamais une pile de rapports.

    L'ancien est supprimé avec ses anomalies (CASCADE), puis un rapport vide est
    créé. Supprimer d'abord et créer ensuite est important : l'unicité
    `(document_version_id)` refuse deux rapports pour une même version, donc
    l'inverse échouerait.
    """
    ancien = (
        db.query(DocumentAudit)
        .filter(DocumentAudit.document_version_id == version.id)
        .first()
    )
    if ancien is not None:
        db.delete(ancien)
        db.flush()

    rapport = DocumentAudit(
        document_version_id=version.id,
        document_type=document_type,
        statut=STATUT_EN_COURS,
        perimetre=[],
        compteurs={},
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
    rapport.statut = STATUT_ECHEC
    rapport.message_statut = (
        "L'analyse n'a pas pu être réalisée. Les vérifications n'ont pas eu lieu : "
        "ce document n'est pas analysé, il n'est pas conforme."
    )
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
        return

    contexte = charger_contexte(db, instance)
    rapport: RapportAudit = auditer(contexte)
    _ecrire(db, rapport_db, rapport)


def _ecrire(db: Session, rapport_db: DocumentAudit, rapport: RapportAudit) -> None:
    rapport_db.document_type = rapport.document_type
    rapport_db.statut = rapport.statut
    rapport_db.perimetre = [p.to_dict() for p in rapport.perimetre]
    # `compteurs` est recalculé depuis les anomalies, jamais saisi : voir la
    # docstring du modèle. Un compteur divergent afficherait un total faux.
    rapport_db.compteurs = rapport.compteurs()
    rapport_db.analyse_le = rapport.analyse_le
    rapport_db.duree_ms = rapport.duree_ms
    rapport_db.message_statut = _message_statut(rapport)

    for anomalie in rapport.anomalies:
        db.add(_ligne(db, rapport_db.id, anomalie))
    db.flush()


def _message_statut(rapport: RapportAudit) -> str | None:
    """Le message quand le rapport n'est pas `termine`. `None` sinon — pas une
    chaîne vide : `NULL` veut dire « rien à signaler », et c'est vérifiable."""
    non_effectues = rapport.controles_non_effectues
    if rapport.statut == "termine" or not non_effectues:
        return None
    details = " ; ".join(
        f"{p.libelle} — {p.detail or 'non effectué'}" for p in non_effectues[:3]
    )
    reste = len(non_effectues) - 3
    return (
        f"{len(non_effectues)} vérification(s) n'ont pas pu être faites. "
        f"Le rapport ne porte que sur ce qui a été vérifié. {details}"
        + (f" (+{reste} autre(s))" if reste > 0 else "")
    )


def _ligne(db: Session, audit_id, anomalie) -> DocumentAuditAnomalie:
    """Un `Anomalie` de l'agent -> une ligne de `document_audit_anomalies`."""
    return DocumentAuditAnomalie(
        audit_id=audit_id,
        code=anomalie.code,
        code_controle=anomalie.code_controle,
        cible_type=anomalie.cible_type,
        cible=anomalie.cible,
        cible_libelle=anomalie.cible_libelle,
        gravite=anomalie.gravite,
        message_court=anomalie.message_court,
        message=anomalie.message,
        champ=anomalie.champ,
        valeur_actuelle=anomalie.valeur_actuelle,
        qui_intervient=anomalie.qui_intervient,
        source=anomalie.source,
        confiance=anomalie.confiance,
        incertitude=anomalie.incertitude,
        notes=list(anomalie.notes) or None,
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
    rapport = (
        db.query(DocumentAudit)
        .filter(DocumentAudit.document_version_id == version.id)
        .first()
    )
    if rapport is None:
        return None, []
    anomalies = _anomalies_ordonnees(db, rapport.id)
    return rapport, anomalies


def lire_audit_par_version(
    db: Session, user: User, project_id: uuid.UUID, document_id: uuid.UUID,
    version_id: uuid.UUID,
) -> tuple[DocumentAudit, list[DocumentAuditAnomalie]]:
    """L'historique : le rapport d'une version PRÉCISE. C'est ce qui permet de
    comparer deux analyses après une régénération."""
    from backend.entrepreneur.models.document import Document

    ligne = (
        db.query(DocumentVersion)
        .join(Document, Document.id == document_id)
        .filter(Document.project_id == project_id, DocumentVersion.id == version_id)
        .first()
    )
    if ligne is None:
        raise DocumentNotFoundError("Version introuvable pour ce document.")
    rapport = (
        db.query(DocumentAudit)
        .filter(DocumentAudit.document_version_id == version_id)
        .first()
    )
    if rapport is None:
        return None, []
    return rapport, _anomalies_ordonnees(db, rapport.id)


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
    return lignes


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
