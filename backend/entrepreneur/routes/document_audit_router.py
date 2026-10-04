"""Routes de l'audit de document — service 1.1.17, phase 3.

## Les quatre routes, et pourquoi il n'y en a pas d'autres

| Route | Rôle |
|---|---|
| `POST .../audit` | Lance l'analyse. Répond `en_cours`, le travail est en fond. |
| `GET .../audit` | Le rapport de la version **courante**. |
| `GET .../audit/versions` | L'historique : un rapport par version. |
| `GET .../audit/versions/{id}` | Le rapport d'une version précise, anomalies comprises. |

Pas de route pour « corriger », pas de route pour « rejouer un seul contrôle » :
l'audit est **reproductible**, donc il se relance en entier ou pas du tout. Un
contrôle isolé ne dirait pas sur quel état du projet il a porté.

## Le rapport est sur la version, pas sur le document

Régénérer un document produit une v2, donc un rapport distinct, et celui de la v1
reste consultable. C'est ce qui rend possible le « 5 anomalies résolues, 2
nouvelles » après une régénération — et c'est la raison d'être de l'historique.

## Un 404 distinct du 403

`DocumentNotFoundError` -> 404 : le document n'existe pas dans CE projet.
`ForbiddenError` -> 403 : il existe mais n'est pas à vous. Confondre les deux
donne à quelqu'un une information sur l'existence d'un document qui n'est pas le
sien.

## Le rapport est-il encore en cours ?

Oui, et le statut le dit. L'écran affiche alors une progression ; il ne doit
jamais présenter une ligne vide comme un dossier sans problème. C'est pour ça que
`en_cours` est un statut **stocké**, et pas une absence de ligne.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.entrepreneur.schemas.document_audit_schemas import (
    AuditHistoriqueRead,
    AuditLancementRead,
    AuditRead,
    AnomalieRead,
    PerimetreRead,
)
from backend.entrepreneur.services import document_audit_service
from backend.entrepreneur.services.document_vault_service import (
    DocumentNotFoundError,
    DocumentVaultError,
)
from backend.entrepreneur.services.project_service import ForbiddenError, ProjectError
from backend.shared.auth.routes.auth_router import get_current_user
from backend.shared.database import get_db
from backend.shared.models.user import User

router = APIRouter(prefix="/projects", tags=["entrepreneur-document-audit"])


@router.get("/audit/document-types", response_model=list[str])
def types_analysables(current_user: User = Depends(get_current_user)) -> list[str]:
    """Les types de document que l'audit couvre.

    Le coffre-fort n'affiche le bouton « Analyser » que pour ceux-là. La liste
    vient de `CONTROLES_PAR_DOCUMENT` : l'ajouter ici serait dupliquer une
    décision du moteur, et le frontend afficherait un bouton qui mène à un
    « aucun contrôle défini » dès qu'un contrôle change de type.
    """
    return document_audit_service.types_analysables()

# Les cibles qui mènent à un écran de rédaction. Repris de la règle serveur
# (`Anomalie.est_ouvrable`) pour que le frontend n'ait pas à refaire le calcul.
_CIBLES_OUVRABLES = ("article", "clause", "valeur")


def _handle_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (ProjectError, DocumentNotFoundError)):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _perimetre(bruts: list[dict] | None) -> list[PerimetreRead]:
    return [PerimetreRead(**brut) for brut in (bruts or [])]


def _audit_read(rapport, anomalies) -> AuditRead:
    perimetre = _perimetre(rapport.perimetre)
    return AuditRead(
        id=rapport.id,
        document_version_id=rapport.document_version_id,
        document_type=rapport.document_type,
        statut=rapport.statut,
        analyse_le=rapport.analyse_le,
        duree_ms=rapport.duree_ms,
        perimetre=perimetre,
        compteurs=rapport.compteurs or {},
        message_statut=rapport.message_statut,
        # Dérivé du périmètre, envoyé explicitement : un tableau vide se confond
        # avec « tout a été vérifié », donc le frontend ne doit pas avoir à le
        # recalculer — et ne doit pas pouvoir l'oublier.
        controles_non_effectues=[
            p for p in perimetre if p.statut == "non_effectue"
        ],
        anomalies=[
            AnomalieRead(
                id=a.id,
                code=a.code,
                code_controle=a.code_controle,
                gravite=a.gravite,
                message_court=a.message_court,
                message=a.message,
                cible_type=a.cible_type,
                cible=a.cible,
                cible_libelle=a.cible_libelle,
                est_ouvrable=bool(a.cible) and a.cible_type in _CIBLES_OUVRABLES,
                champ=a.champ,
                valeur_actuelle=a.valeur_actuelle,
                qui_intervient=a.qui_intervient,
                source=a.source,
                confiance=a.confiance,
                incertitude=a.incertitude,
                notes=list(a.notes) if a.notes else None,
                statut=a.statut,
                signalee_fausse_motif=a.signalee_fausse_motif,
            )
            for a in anomalies
        ],
    )


# ------------------------------------------------------------------ le lancement


@router.post(
    "/{project_id}/documents/{document_id}/audit",
    response_model=AuditLancementRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def lancer_audit(
    project_id: UUID,
    document_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditLancementRead:
    """Demande une analyse. 202 + `en_cours` : le travail est en fond.

    Le 202 et non le 200 est ce qui permet au frontend de distinguer « accepté »
    de « terminé » sans connaître la durée de l'analyse. Et un rapport déjà
    présent est **remplacé**, pas empilé : relancer sert quand on vient de
    corriger son projet et qu'on veut savoir si le rapport suit.
    """
    try:
        rapport = document_audit_service.lancer_audit(
            db, current_user, project_id, document_id
        )
    except (
        ProjectError,
        DocumentVaultError,
        document_audit_service.DocumentAuditError,
    ) as exc:
        raise _handle_error(exc)

    background_tasks.add_task(document_audit_service.executer_audit, rapport.id)
    return AuditLancementRead(
        id=rapport.id,
        document_version_id=rapport.document_version_id,
        statut=rapport.statut,
    )


# -------------------------------------------------------------------- la lecture


@router.get(
    "/{project_id}/documents/{document_id}/audit",
    response_model=AuditRead,
    responses={404: {"description": "Aucun rapport pour la version courante"}},
)
def lire_audit(
    project_id: UUID,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditRead:
    try:
        rapport, anomalies = document_audit_service.lire_audit(
            db, current_user, project_id, document_id
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    if rapport is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ce document n'a pas encore été analysé.",
        )
    return _audit_read(rapport, anomalies)


@router.get(
    "/{project_id}/documents/{document_id}/audit/versions",
    response_model=list[AuditHistoriqueRead],
)
def lister_audits(
    project_id: UUID,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditHistoriqueRead]:
    try:
        rapports = document_audit_service.lister_audits(
            db, current_user, project_id, document_id
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    return [
        AuditHistoriqueRead(
            id=r.id,
            document_version_id=r.document_version_id,
            document_type=r.document_type,
            statut=r.statut,
            analyse_le=r.analyse_le,
            compteurs=r.compteurs or {},
        )
        for r in rapports
    ]


@router.get(
    "/{project_id}/documents/{document_id}/audit/versions/{version_id}",
    response_model=AuditRead,
    responses={404: {"description": "Aucun rapport pour cette version"}},
)
def lire_audit_version(
    project_id: UUID,
    document_id: UUID,
    version_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditRead:
    try:
        rapport, anomalies = document_audit_service.lire_audit_par_version(
            db, current_user, project_id, document_id, version_id
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    if rapport is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cette version du document n'a pas été analysée.",
        )
    return _audit_read(rapport, anomalies)
