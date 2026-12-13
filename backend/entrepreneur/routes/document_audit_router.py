"""Routes de l'audit de document — service 1.1.17, phase 3.

## Les quatre routes, et pourquoi il n'y en a pas d'autres

| Route | Rôle |
|---|---|
| `POST .../audit` | Lance l'analyse. Répond `en_cours`, le travail est en fond. |
| `GET .../audit` | Le rapport de la version **courante**. |
| `GET .../audit/reports` | L'historique : toutes les analyses, de la plus récente à la plus ancienne. |
| `GET .../audit/reports/{id}` | Une analyse précise (par son identifiant), anomalies comprises. |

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

import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.entrepreneur.schemas.document_audit_schemas import (
    AuditDernierRead,
    AuditHistoriqueRead,
    AuditLancementRead,
    AuditRead,
    AnomalieRead,
    cibles_additionnelles_read,
    EtapeRead,
    PerimetreRead,
    PreuveRead,
    ProgressionRead,
    SignalementCreate,
)
from backend.entrepreneur.services import (
    document_audit_pdf_service,
    document_audit_presentation_service as presentation,
    document_audit_service,
    document_audit_signalement_service,
)
from backend.entrepreneur.services.document_audit_progression_service import resume as resume_progression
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
    return [
        PerimetreRead(
            **brut,
            limite=presentation.limite_perimetre(
                brut.get("code_controle", ""),
                brut.get("statut", ""),
                brut.get("detail"),
                brut.get("blocs_non_verifies"),
            ),
        )
        for brut in (bruts or [])
    ]


def _preuves(a, cibles) -> tuple[list[PreuveRead] | None, list[str] | None]:
    """Passages en conflit (INT-3) : le bloc principal puis les blocs additionnels."""
    if not cibles:
        return None, None
    blocs = [
        {
            "libelle": a.cible_libelle or a.cible or "Partie du document",
            "cible": a.cible,
            "cible_type": a.cible_type,
            "est_ouvrable": bool(a.cible) and a.cible_type in _CIBLES_OUVRABLES,
        },
        *(
            {
                "libelle": c.cible_libelle or c.cible or "Partie du document",
                "cible": c.cible,
                "cible_type": c.cible_type,
                "est_ouvrable": c.est_ouvrable,
            }
            for c in cibles
        ),
    ]
    trouve = presentation.preuves(blocs, list(a.notes) if a.notes else None)
    if trouve is None:
        return None, None
    liste, restantes = trouve
    return [PreuveRead(**p) for p in liste], restantes or None


def _anomalie_read(a) -> AnomalieRead:
    """Une seule construction, partagée par le rapport et par le signalement."""
    cibles = cibles_additionnelles_read(a)
    preuves, notes_restantes = _preuves(a, cibles)
    return AnomalieRead(
        id=a.id,
        code=a.code,
        code_controle=a.code_controle,
        famille=a.famille,
        gravite=a.gravite,
        message_court=a.message_court,
        message=a.message,
        cible_type=a.cible_type,
        cible=a.cible,
        # Pas de cible = anomalie sur l'ensemble du document : un libellé lisible, jamais « (sans cible) ».
        cible_libelle=a.cible_libelle or (None if a.cible else presentation.libelle_sans_cible(a.famille)),
        est_ouvrable=bool(a.cible) and a.cible_type in _CIBLES_OUVRABLES,
        cibles_additionnelles=cibles,
        champ=a.champ,
        valeur_actuelle=a.valeur_actuelle,
        valeur_vivante=a.valeur_vivante,
        qui_intervient=a.qui_intervient,
        regle_resolution=a.regle_resolution,
        base_legale=a.base_legale,
        correction_proposee=a.correction_proposee,
        reformulation_proposee=a.reformulation_proposee,
        source=a.source,
        confiance=a.confiance,
        incertitude=a.incertitude,
        notes=list(a.notes) if a.notes else None,
        explication=a.explication,
        preuves=preuves,
        notes_restantes=notes_restantes,
        pourquoi_demande=presentation.pourquoi_demande(a.famille, a.base_legale),
        que_faire=presentation.que_faire(a.famille, a.code_controle),
        a_confirmer=presentation.a_confirmer(a.source),
        statut=a.statut,
        signalee_fausse_motif=a.signalee_fausse_motif,
    )


def _etapes(rapport) -> list[EtapeRead]:
    return [EtapeRead(**e) for e in (rapport.etapes or [])]


def _progression(rapport) -> ProgressionRead:
    return ProgressionRead(**resume_progression(rapport.etapes))


def _audit_read(rapport, anomalies, document_nom: str | None) -> AuditRead:
    perimetre = _perimetre(rapport.perimetre)
    return AuditRead(
        id=rapport.id,
        document_version_id=rapport.document_version_id,
        document_type=rapport.document_type,
        document_nom=document_nom,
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
            _anomalie_read(a)
            for a in anomalies
        ],
        etapes=_etapes(rapport),
        progression=_progression(rapport),
        en_pause_jusqua=rapport.en_pause_jusqua if rapport.statut == "en_cours" else None,
        message_pause=presentation.message_pause(
            rapport.en_pause_jusqua, datetime.now(timezone.utc), rapport.statut
        ),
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
    de « terminé » sans connaître la durée de l'analyse. Chaque appel crée un
    **nouveau** rapport (spec 1-P.3) : l'ancien reste consultable. Le rapport reste
    `en_cours` tant que les contrôles LLM n'ont pas fini ; ses anomalies rapides
    sont lisibles dès qu'elles sont écrites.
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
    return _audit_read(rapport, anomalies, document_audit_service.nom_fichier_du_rapport(db, rapport))


@router.get("/{project_id}/audit/latest", response_model=list[AuditDernierRead])
def derniers_audits(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditDernierRead]:
    """La dernière analyse de chaque document du projet (coffre-fort : une requête pour la liste)."""
    try:
        lignes = document_audit_service.derniers_audits_du_projet(db, current_user, project_id)
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    return [
        AuditDernierRead(
            document_id=document_id,
            audit_id=r.id,
            statut=r.statut,
            analyse_le=r.analyse_le,
            nb_points=(r.compteurs or {}).get("total", 0),
            progression=_progression(r),
        )
        for document_id, r in lignes
    ]


@router.get(
    "/{project_id}/documents/{document_id}/audit/reports",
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
            progression=_progression(r),
        )
        for r in rapports
    ]


@router.get(
    "/{project_id}/documents/{document_id}/audit/reports/{audit_id}",
    response_model=AuditRead,
    responses={404: {"description": "Analyse introuvable pour ce document"}},
)
def lire_audit_analyse(
    project_id: UUID,
    document_id: UUID,
    audit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditRead:
    try:
        rapport, anomalies = document_audit_service.lire_audit_par_id(
            db, current_user, project_id, document_id, audit_id
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    if rapport is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cette analyse est introuvable pour ce document.",
        )
    return _audit_read(rapport, anomalies, document_audit_service.nom_fichier_du_rapport(db, rapport))


# ------------------------------------------------------------ « Signaler une erreur »


@router.post(
    "/{project_id}/documents/{document_id}/audit/anomalies/{anomalie_id}/signalement",
    response_model=AnomalieRead,
    responses={404: {"description": "Anomalie introuvable pour ce document"}},
)
def signaler_erreur(
    project_id: UUID,
    document_id: UUID,
    anomalie_id: UUID,
    corps: SignalementCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalieRead:
    """L'utilisateur dit qu'une anomalie est fausse (garde-fou 4).

    Ne supprime rien et ne touche pas au document : l'anomalie reste dans le rapport, marquée
    `signalee_fausse`. Renvoie l'anomalie à jour pour que l'écran remplace la ligne sans recharger.
    """
    try:
        ligne = document_audit_signalement_service.signaler_fausse(
            db, current_user, project_id, document_id, anomalie_id, corps.motif
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    return _anomalie_read(ligne)


@router.delete(
    "/{project_id}/documents/{document_id}/audit/anomalies/{anomalie_id}/signalement",
    response_model=AnomalieRead,
    responses={404: {"description": "Anomalie introuvable pour ce document"}},
)
def annuler_signalement_erreur(
    project_id: UUID,
    document_id: UUID,
    anomalie_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalieRead:
    """Retire un signalement fait par erreur : l'anomalie redevient `ouvert`, sans motif."""
    try:
        ligne = document_audit_signalement_service.annuler_signalement(
            db, current_user, project_id, document_id, anomalie_id
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    return _anomalie_read(ligne)


# ------------------------------------------------------------------- l'export PDF


@router.get(
    "/{project_id}/documents/{document_id}/audit/reports/{audit_id}/pdf",
    responses={
        404: {"description": "Analyse introuvable pour ce document"},
        409: {"description": "Analyse encore en cours"},
    },
)
def exporter_audit_pdf(
    project_id: UUID,
    document_id: UUID,
    audit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Une analyse en PDF : exactement ce que l'écran affiche, autre rendu.

    Passe par `lire_audit_par_id` (donc par les mêmes contrôles d'accès que l'écran) puis par
    `_audit_read` : le PDF consomme le même objet que l'API, sans seconde source de vérité.
    Désignée par son identifiant, et pas par sa version de document ni « la courante » : une version
    peut avoir plusieurs analyses et l'écran peut afficher une ancienne, le bouton doit exporter ce
    qu'on voit. 409 tant que l'analyse tourne : un PDF partiel passerait pour complet.
    """
    try:
        rapport, anomalies = document_audit_service.lire_audit_par_id(
            db, current_user, project_id, document_id, audit_id
        )
    except (ProjectError, DocumentVaultError) as exc:
        raise _handle_error(exc)
    if rapport is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cette analyse est introuvable pour ce document.",
        )
    if rapport.statut == "en_cours":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="L'analyse est encore en cours : réessayez quand elle est terminée.",
        )
    pdf = document_audit_pdf_service.build_audit_report_pdf(
        _audit_read(rapport, anomalies, document_audit_service.nom_fichier_du_rapport(db, rapport))
    )
    type_doc = re.sub(r"[^a-z0-9_-]", "", (rapport.document_type or "document").lower()) or "document"
    nom = f"analyse-{type_doc}-{rapport.analyse_le:%Y-%m-%d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{nom}"'},
    )
