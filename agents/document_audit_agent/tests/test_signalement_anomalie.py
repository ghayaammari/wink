"""Garde-fou 4 — « Signaler une erreur ». Aucune base, aucun réseau.

Lancer : python agents/document_audit_agent/tests/test_signalement_anomalie.py

Garanties testées :
- le signalement marque l'anomalie sans rien supprimer ni toucher au message ;
- il est idempotent (la date d'origine ne bouge pas) ;
- le motif est facultatif, nettoyé et borné ;
- la requête remonte anomalie -> rapport -> version -> document -> projet (pas d'accès par le seul id).
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from backend.entrepreneur.services import document_audit_signalement_service as svc  # noqa: E402

T0 = datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc)


def ligne(**kw):
    base = dict(statut="ouvert", signalee_fausse_le=None, signalee_fausse_motif=None,
                message="Le capital diffère.")
    base.update(kw)
    return SimpleNamespace(**base)


def test_le_signalement_marque_l_anomalie_et_garde_le_message():
    a = ligne()
    svc.appliquer_signalement(a, "C'est faux", T0)
    assert a.statut == "signalee_fausse" and a.signalee_fausse_le == T0
    assert a.signalee_fausse_motif == "C'est faux" and a.message == "Le capital diffère."


def test_le_motif_est_facultatif():
    a = ligne()
    svc.appliquer_signalement(a, None, T0)
    assert a.statut == "signalee_fausse" and a.signalee_fausse_motif is None


def test_un_second_signalement_garde_la_date_d_origine_et_remplace_le_motif():
    a = ligne()
    svc.appliquer_signalement(a, "premier", T0)
    svc.appliquer_signalement(a, "second", T0 + timedelta(hours=1))
    assert a.signalee_fausse_le == T0 and a.signalee_fausse_motif == "second"


def test_un_second_signalement_sans_motif_ne_perd_pas_le_motif():
    a = ligne()
    svc.appliquer_signalement(a, "premier", T0)
    svc.appliquer_signalement(a, "   ", T0 + timedelta(hours=1))
    assert a.signalee_fausse_motif == "premier"


def test_le_motif_est_nettoye_et_borne():
    assert svc.nettoyer_motif("  bonjour \n") == "bonjour"
    assert svc.nettoyer_motif("") is None and svc.nettoyer_motif(None) is None
    assert len(svc.nettoyer_motif("x" * 5000)) == svc.MOTIF_MAX_CARACTERES


def test_annuler_remet_l_anomalie_ouverte_sans_motif_ni_date():
    a = ligne()
    svc.appliquer_signalement(a, "faux", T0)
    svc.retirer_signalement(a)
    assert a.statut == "ouvert" and a.signalee_fausse_le is None and a.signalee_fausse_motif is None
    assert a.message == "Le capital diffère."


def test_annuler_est_idempotent_et_ne_touche_pas_un_autre_statut():
    a = ligne()
    svc.retirer_signalement(a)
    assert a.statut == "ouvert"
    b = ligne(statut="corrigee")
    svc.retirer_signalement(b)
    assert b.statut == "corrigee"


def test_signaler_apres_annulation_reprend_une_date_neuve():
    a = ligne()
    svc.appliquer_signalement(a, "x", T0)
    svc.retirer_signalement(a)
    svc.appliquer_signalement(a, "y", T0 + timedelta(hours=2))
    assert a.signalee_fausse_le == T0 + timedelta(hours=2)


def test_la_requete_remonte_jusqu_au_projet():
    sql = str(
        svc._requete_anomalie(Session(), "p", "d", "a").statement.compile(dialect=postgresql.dialect())
    ).lower()
    for table in ("document_audits", "document_versions", "documents"):
        assert f"join {table}" in sql, table
    assert "documents.project_id" in sql and "documents.id" in sql


if __name__ == "__main__":
    echecs = 0
    for nom, fonction in sorted(globals().items()):
        if not nom.startswith("test_") or not callable(fonction):
            continue
        try:
            fonction()
            print(f"  OK    {nom}")
        except Exception as exc:  # noqa: BLE001
            echecs += 1
            print(f"  ECHEC {nom}\n          {type(exc).__name__}: {exc}")
    print()
    print("  TOUT PASSE" if not echecs else f"  {echecs} ECHEC(S)")
    raise SystemExit(1 if echecs else 0)
