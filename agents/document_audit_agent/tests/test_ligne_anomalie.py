"""`_ligne` : chaque champ de l'`Anomalie` de l'agent doit arriver dans la ligne de base.

Sans base de données : on construit la ligne (objet SQLAlchemy) sans l'enregistrer.
`_ligne` copie les champs un par un ; un champ oublié donne une colonne vide en silence
(c'était le cas de `base_legale`). Ce test compare les deux listes, donc il échoue aussi
pour un champ AJOUTÉ plus tard à `Anomalie` et oublié dans `_ligne`.
"""
from __future__ import annotations

import os
import sys
import uuid
from dataclasses import fields
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

from agents.document_audit_agent.anomalie import FAMILLE_INT, Anomalie  # noqa: E402
from backend.entrepreneur.models.document_audit_anomalie import DocumentAuditAnomalie  # noqa: E402
from backend.entrepreneur.services.document_audit_service import _ligne  # noqa: E402

CYCLE_DE_VIE = {"statut", "signalee_fausse_le", "signalee_fausse_motif", "decidee_le"}
"""Posés par la base (défaut) ou par une action de l'utilisateur, jamais par l'agent."""
LISTES = {"cibles_additionnelles", "notes"}
DICTS = {"valeur_a_appliquer"}


def _anomalie_remplie() -> Anomalie:
    anomalie = Anomalie(code="c", message_court="m", message="m", famille=FAMILLE_INT)
    for champ in fields(Anomalie):
        if champ.name in CYCLE_DE_VIE or champ.name == "famille":
            continue
        if champ.name in LISTES:
            valeur = [{"k": champ.name}] if champ.name == "cibles_additionnelles" else [champ.name]
        elif champ.name in DICTS:
            valeur = {"k": champ.name}
        else:
            valeur = f"valeur-{champ.name}"
        setattr(anomalie, champ.name, valeur)
    return anomalie


def test_chaque_champ_de_l_anomalie_qui_a_une_colonne_est_copie():
    colonnes = set(DocumentAuditAnomalie.__table__.columns.keys())
    anomalie = _anomalie_remplie()
    ligne = _ligne(None, uuid.uuid4(), anomalie)
    oublies = [
        champ.name
        for champ in fields(Anomalie)
        if champ.name in colonnes
        and champ.name not in CYCLE_DE_VIE
        and getattr(ligne, champ.name) != getattr(anomalie, champ.name)
    ]
    assert oublies == [], f"champs de l'anomalie non copiés vers la table : {oublies}"


def test_les_libelles_longs_ne_sont_pas_limites_a_255_caracteres():
    for nom in ("cible_libelle", "message_court"):
        assert getattr(DocumentAuditAnomalie.__table__.columns[nom].type, "length", None) is None, nom
