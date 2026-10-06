"""« Signaler une erreur » sur une anomalie de l'audit — service 1.1.17, garde-fou 4.

## Pourquoi un fichier à part

`document_audit_service.py` gère le cycle de vie d'un RAPPORT (lancer, exécuter, lire). Ici on
écrit sur une ANOMALIE déjà produite, à la demande de l'utilisateur : une autre responsabilité,
qui grandira seule (annuler un signalement, exporter le corpus de corrections) sans toucher au
moteur d'audit.

## Ce que fait un signalement, et ce qu'il ne fait pas

- Il passe `statut` à `signalee_fausse` et garde l'horodatage et le motif (facultatif).
- Il ne supprime rien et ne change aucun compteur : le rapport reste le constat de ce que
  l'automatique a produit. Effacer une anomalie « fausse » masquerait justement la dérive que
  ce bouton sert à mesurer.
- Il ne modifie jamais le document (règle 10 de la spec).
- Il s'annule (`annuler_signalement`) : l'anomalie redevient `ouvert`, motif et date effacés, car un
  signalement retiré n'affirme plus rien et ne doit pas fausser la mesure de dérive.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Query, Session

from backend.entrepreneur.models.document_audit import DocumentAudit
from backend.entrepreneur.models.document_audit_anomalie import DocumentAuditAnomalie
from backend.entrepreneur.models.document_version import DocumentVersion
from backend.entrepreneur.services.document_vault_service import DocumentNotFoundError
from backend.entrepreneur.services.project_service import get_owned_project
from backend.shared.models.user import User

STATUT_SIGNALEE = "signalee_fausse"
MOTIF_MAX_CARACTERES = 1000


def _requete_anomalie(
    db: Session, project_id: uuid.UUID, document_id: uuid.UUID, anomalie_id: uuid.UUID
) -> Query:
    """L'anomalie, SEULEMENT si elle appartient à un rapport de ce document, dans ce projet.

    Les jointures remontent anomalie -> rapport -> version -> document -> projet : chercher
    l'anomalie par son seul id laisserait un utilisateur signaler celle d'un autre en devinant
    un UUID.
    """
    from backend.entrepreneur.models.document import Document

    return (
        db.query(DocumentAuditAnomalie)
        .join(DocumentAudit, DocumentAudit.id == DocumentAuditAnomalie.audit_id)
        .join(DocumentVersion, DocumentVersion.id == DocumentAudit.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .filter(
            DocumentAuditAnomalie.id == anomalie_id,
            Document.id == document_id,
            Document.project_id == project_id,
        )
    )


def nettoyer_motif(motif: str | None) -> str | None:
    """Motif libre : espaces retirés, vide = absent, tronqué à la limite."""
    propre = (motif or "").strip()
    return propre[:MOTIF_MAX_CARACTERES] or None


def appliquer_signalement(
    ligne: DocumentAuditAnomalie, motif: str | None, maintenant: datetime
) -> None:
    """Marque l'anomalie. Idempotent : un second signalement ne déplace pas la date d'origine
    (un double clic ne doit pas réécrire l'historique), mais un motif fourni remplace le précédent."""
    ligne.statut = STATUT_SIGNALEE
    if ligne.signalee_fausse_le is None:
        ligne.signalee_fausse_le = maintenant
    propre = nettoyer_motif(motif)
    if propre is not None:
        ligne.signalee_fausse_motif = propre


def _charger(
    db: Session, user: User, project_id: uuid.UUID, document_id: uuid.UUID, anomalie_id: uuid.UUID
) -> DocumentAuditAnomalie:
    project = get_owned_project(db, user, project_id)
    ligne = _requete_anomalie(db, project.id, document_id, anomalie_id).first()
    if ligne is None:
        raise DocumentNotFoundError("Anomalie introuvable pour ce document.")
    return ligne


def retirer_signalement(ligne: DocumentAuditAnomalie) -> None:
    """Remet l'anomalie à `ouvert`. N'agit que sur un signalement : un autre statut
    (`corrigee`, `ignoree`) n'est pas à l'utilisateur de le défaire ici. Idempotent."""
    if ligne.statut != STATUT_SIGNALEE:
        return
    ligne.statut = "ouvert"
    ligne.signalee_fausse_le = None
    ligne.signalee_fausse_motif = None


def signaler_fausse(
    db: Session,
    user: User,
    project_id: uuid.UUID,
    document_id: uuid.UUID,
    anomalie_id: uuid.UUID,
    motif: str | None,
) -> DocumentAuditAnomalie:
    ligne = _charger(db, user, project_id, document_id, anomalie_id)
    appliquer_signalement(ligne, motif, datetime.now(timezone.utc))
    db.commit()
    db.refresh(ligne)
    return ligne


def annuler_signalement(
    db: Session,
    user: User,
    project_id: uuid.UUID,
    document_id: uuid.UUID,
    anomalie_id: uuid.UUID,
) -> DocumentAuditAnomalie:
    ligne = _charger(db, user, project_id, document_id, anomalie_id)
    retirer_signalement(ligne)
    db.commit()
    db.refresh(ligne)
    return ligne
