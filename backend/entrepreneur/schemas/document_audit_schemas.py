"""Schémas Pydantic de l'audit de document (service 1.1.17, phase 3).

## Ce que le frontend reçoit, et ce qu'il ne reçoit pas

Il reçoit le rapport, le périmètre, et les anomalies. Il ne reçoit **aucun
verdict** : ni score, ni priorité, ni « conforme ». Le rapport compte (`5
bloquants, 1 important`) et la liste des anomalies le nomme ; il ne conclut pas
à la place de l'utilisateur, parce qu'une conclusion qu'il ne peut pas vérifier
le pousse à cesser de chercher.

## `controles_non_effectues` est toujours présent

Un tableau vide se confond avec « tout a été vérifié ». Le champ est donc
systématiquement envoyé — dérivé du périmètre, pour que le frontend ne puisse
pas l'oublier en affichant un simple « 0 anomalie ».

`est_ouvrable` est calculé, pas stocké

C'est la même règle que `DocumentAuditAnomalie.est_ouvrable` : une anomalie sans
cible ne mène nulle part, et un frontend qui afficherait quand même un bouton
« voir » ferait pire qu'un bouton absent.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

# Gravités et statuts repris des modèles, pour que le frontend ne réinvente pas
# la liste et qu'une valeur ajoutée côté backend ne soit pas rejetée à l'affichage.
GRAVITES = ("bloquant", "important", "mineur")
STATUTS_RAPPORT = ("en_cours", "termine", "partiel", "echec")
STATUTS_PERIMETRE = ("effectue", "sans_anomalie", "avec_anomalies", "non_effectue")
CIBLES_OUVRABLES = ("article", "clause", "valeur")


class AnomalieRead(BaseModel):
    """Une anomalie telle que l'écran l'affiche."""

    id: UUID
    code: str
    code_controle: str
    gravite: str
    message_court: str
    message: str
    cible_type: str
    cible: str | None
    cible_libelle: str | None
    est_ouvrable: bool
    """`cible` renseignée ET `cible_type` qui mène quelque part. Calculé ici pour
    que le frontend n'ait pas à refaire la règle — et qu'une anomalie sans cible
    n'affiche pas un bouton qui ne fonctionne pas."""
    champ: str | None
    valeur_actuelle: str | None
    qui_intervient: str | None
    source: str
    confiance: str
    incertitude: str | None
    """Pourquoi le contrôle a pu se tromper. Vide quand il n'a pas de doute —
    et son absence est un signal en soi, pas un oubli."""
    notes: list[str] | None
    statut: str
    signalee_fausse_motif: str | None


class PerimetreRead(BaseModel):
    """Ce qu'un contrôle a couvert, y compris ce qu'il n'a PAS pu couvrir."""

    code_controle: str
    libelle: str
    statut: str
    nb_anomalies: int
    duree_ms: int
    detail: str | None


class AuditRead(BaseModel):
    """Le rapport d'une version de document.

    `statut` est `en_cours` tant que le travail de fond n'a pas fini : l'écran
    affiche alors une progression, et surtout ne présente PAS une ligne vide
    comme un dossier sans problème.
    """

    id: UUID
    document_version_id: UUID
    document_type: str
    statut: str
    analyse_le: datetime
    duree_ms: int | None
    perimetre: list[PerimetreRead]
    compteurs: dict[str, int]
    message_statut: str | None
    """Ce qui n'a pas pu être vérifié, en clair. `None` quand tout a été
    effectué — `None` et `""` ne veulent pas dire la même chose ici."""
    anomalies: list[AnomalieRead]
    controles_non_effectues: list[PerimetreRead]
    """Dérivé du périmètre, envoyé explicitement pour que l'écran n'ait pas à
    le recalculer — et ne puisse pas l'oublier."""


class AuditHistoriqueRead(BaseModel):
    """Une ligne de l'historique des analyses d'un document."""

    id: UUID
    document_version_id: UUID
    document_type: str
    statut: str
    analyse_le: datetime
    compteurs: dict[str, int]


class AuditLancementRead(BaseModel):
    """Ce que renvoie le POST de lancement.

    `statut: en_cours` est la réponse normale : le travail est en fond. Le
    frontend affiche une progression et relit en polling ; il ne doit pas attendre
    le rapport dans la réponse.
    """

    id: UUID
    document_version_id: UUID
    statut: str
