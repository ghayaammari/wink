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

from pydantic import BaseModel, Field

# Gravités et statuts repris des modèles, pour que le frontend ne réinvente pas
# la liste et qu'une valeur ajoutée côté backend ne soit pas rejetée à l'affichage.
GRAVITES = ("bloquant", "important", "mineur")
STATUTS_RAPPORT = ("en_cours", "termine", "partiel", "echec")
STATUTS_PERIMETRE = ("effectue", "sans_anomalie", "avec_anomalies", "non_effectue")
CIBLES_OUVRABLES = ("article", "clause", "valeur")


class CibleRead(BaseModel):
    """Un bloc visé par une anomalie (les blocs en plus de `cible`, INT-3)."""

    cible_type: str
    cible: str | None
    cible_libelle: str | None
    est_ouvrable: bool
    """Même règle que pour la cible principale, calculée côté serveur."""


def cibles_additionnelles_read(anomalie) -> list[CibleRead] | None:
    """Les blocs en plus de `cible`, avec `est_ouvrable` calculé comme pour la
    principale. `None` quand il n'y en a pas (contrôle à une seule cible)."""
    if not anomalie.cibles_additionnelles:
        return None
    return [
        CibleRead(
            cible_type=c.get("cible_type", "document"),
            cible=c.get("cible"),
            cible_libelle=c.get("cible_libelle"),
            est_ouvrable=bool(c.get("cible")) and c.get("cible_type") in CIBLES_OUVRABLES,
        )
        for c in anomalie.cibles_additionnelles
    ]


class PreuveRead(BaseModel):
    """Un passage du document en conflit avec un autre (INT-3), avec sa citation."""

    libelle: str
    cible: str | None
    cible_type: str
    est_ouvrable: bool
    citation: str | None
    """Le texte imprimé à cet endroit ; `None` si la note du contrôle n'a pas pu lui être rattachée."""


class AnomalieRead(BaseModel):
    """Une anomalie telle que l'écran l'affiche."""

    id: UUID
    code: str
    code_controle: str
    famille: str
    """`INT` | `OBS` | `LEG` : la question à laquelle répond l'anomalie."""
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
    cibles_additionnelles: list[CibleRead] | None
    """Les autres blocs en conflit (INT-3), `None` pour un contrôle à une seule cible."""
    champ: str | None
    valeur_actuelle: str | None
    valeur_vivante: str | None
    """La valeur actuelle du profil (OBS), à côté de `valeur_actuelle` (imprimée)."""
    qui_intervient: str | None
    regle_resolution: str | None
    """INT-3 : quelle règle d'interprétation s'applique, telle qu'écrite en base.
    Un texte explicatif, jamais une correction appliquée au document."""
    base_legale: str | None = None
    """LEG : la référence légale de l'obligation (ex. « C. com. L210-2 »), telle que
    retrouvée en base. `None` quand elle n'a pas pu être vérifiée : jamais inventée."""
    correction_proposee: str | None = None
    """Un texte proposé à l'utilisateur, jamais appliqué au document (règle 10)."""
    reformulation_proposee: str | None = None
    """Idem : une proposition de rédaction, jamais une écriture."""
    source: str
    confiance: str
    incertitude: str | None
    """Pourquoi le contrôle a pu se tromper. Vide quand il n'a pas de doute —
    et son absence est un signal en soi, pas un oubli."""
    notes: list[str] | None
    explication: str | None = None
    """Spec 4.B : « pourquoi c'est un problème ». `None` : pas d'explication — le
    `message` suffit et reste la seule source des faits."""
    preuves: list[PreuveRead] | None = None
    """INT-3 : les passages en conflit côte à côte. `None` pour un contrôle à une seule cible."""
    notes_restantes: list[str] | None = None
    """Les notes non rattachées à un passage (rendues en liste). Avec `preuves`, remplacent `notes`."""
    pourquoi_demande: str | None = None
    """LEG : « La loi demande de prévoir cette mention (réf.) ». Construit côté serveur."""
    que_faire: str | None = None
    """La marche à suivre, en une phrase, pour une absence signalée (C-01)."""
    a_confirmer: str | None = None
    """Réserve affichée quand le constat vient d'un modèle : un jugement, pas un calcul."""
    statut: str
    signalee_fausse_motif: str | None


class SignalementCreate(BaseModel):
    """Corps de « Signaler une erreur » : un motif libre, facultatif."""

    motif: str | None = Field(default=None, max_length=1000)
    """Facultatif : demander un texte à chaque signalement ferait renoncer à signaler."""


class PerimetreRead(BaseModel):
    """Ce qu'un contrôle a couvert, y compris ce qu'il n'a PAS pu couvrir."""

    code_controle: str
    libelle: str
    statut: str
    nb_anomalies: int
    duree_ms: int
    detail: str | None
    limite: str | None = None
    """Ce que ce contrôle n'a pas couvert, en langage simple (construit côté serveur). `None` :
    il a porté sur tout le document. Remplace `detail` à l'écran ; `detail` reste pour le PDF."""
    blocs_non_verifies: list[str] = []
    """Spec 1-P.2 : les parties du document introuvables dans le PDF, donc non vérifiées
    par ce contrôle. Vide = le contrôle a porté sur tout le document. Défaut `[]` : les
    rapports écrits avant ce champ n'en ont pas."""


class EtapeRead(BaseModel):
    """Une étape de l'analyse : où elle en est, avec son résultat quand elle est finie."""

    code: str
    libelle: str
    statut: str
    """`en_attente`, `en_cours`, `en_pause`, `termine` ou `echec`. `termine` veut dire « l'étape
    a eu lieu », jamais « le document est bon »."""
    fait: int | None = None
    total: int | None = None
    """Compteurs réels (lots examinés / lots à examiner). `None` : l'étape n'en a pas — l'écran
    n'invente jamais un pourcentage."""
    nb_anomalies: int | None = None
    debut: datetime | None = None
    fin: datetime | None = None


class ProgressionRead(BaseModel):
    """Résumé de l'avancement, pour la barre globale et le bouton du coffre-fort."""

    terminees: int = 0
    total: int = 0
    """`0` : progression inconnue (rapport écrit avant ce champ). L'écran n'affiche alors rien."""
    etape_en_cours: str | None = None


class AuditRead(BaseModel):
    """Le rapport d'une version de document.

    `statut` est `en_cours` tant que le travail de fond n'a pas fini : l'écran
    affiche alors une progression, et surtout ne présente PAS une ligne vide
    comme un dossier sans problème.
    """

    id: UUID
    document_version_id: UUID
    document_type: str
    document_nom: str | None = None
    """Le nom du fichier analysé, tel qu'enregistré dans le coffre-fort. `None` : inconnu."""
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
    etapes: list[EtapeRead] = []
    """L'avancement étape par étape. Vide pour un rapport écrit avant ce champ."""
    progression: ProgressionRead = ProgressionRead()
    en_pause_jusqua: datetime | None = None
    message_pause: str | None = None
    """Quand toutes les clés du modèle sont en pause, la phrase pour l'utilisateur (reprise
    estimée). `None` sinon, et toujours `None` une fois le rapport clos."""


class AuditHistoriqueRead(BaseModel):
    """Une ligne de l'historique des analyses d'un document."""

    id: UUID
    document_version_id: UUID
    document_type: str
    statut: str
    analyse_le: datetime
    compteurs: dict[str, int]
    progression: ProgressionRead = ProgressionRead()


class AuditDernierRead(BaseModel):
    """La dernière analyse d'un document, résumée : de quoi choisir le libellé du bouton du
    coffre-fort sans charger le rapport."""

    document_id: UUID
    audit_id: UUID
    statut: str
    analyse_le: datetime
    nb_points: int = 0
    """Nombre de points relevés à ce stade (`compteurs.total`). Provisoire tant que `statut` est
    `en_cours`."""
    progression: ProgressionRead = ProgressionRead()


class AuditLancementRead(BaseModel):
    """Ce que renvoie le POST de lancement.

    `statut: en_cours` est la réponse normale : le travail est en fond. Le
    frontend affiche une progression et relit en polling ; il ne doit pas attendre
    le rapport dans la réponse.
    """

    id: UUID
    document_version_id: UUID
    statut: str
