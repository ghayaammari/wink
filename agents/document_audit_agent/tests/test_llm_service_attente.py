"""Reprise sur limite de débit : l'attente annoncée par le fournisseur est lue, et une
attente trop longue (limite journalière) fait échouer tout de suite."""
from __future__ import annotations

import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from backend.entrepreneur.services import document_audit_llm_service as svc  # noqa: E402


@pytest.mark.parametrize("message, attendu", [
    ("Rate limit ... Please try again in 5m32.64s. Need more tokens?", 332.64),
    ("Please try again in 1.5s.", 1.5),
    ("Please try again in 250ms", 0.25),
    ("Please try again in 2h3m4s", 7384.0),
    ("pas d'indication d'attente", None),
    ("", None),
])
def test_lecture_de_l_attente_annoncee(message, attendu):
    lu = svc.attente_suggeree(message)
    assert (lu is None) if attendu is None else abs(lu - attendu) < 1e-6


class Limite(Exception):
    status_code = 429


def _client_qui_echoue(monkeypatch, message, nb_echecs):
    """Branche un faux client Groq qui lève 429 `nb_echecs` fois puis répond."""
    appels = {"n": 0}

    class Completions:
        def create(self, **_):
            appels["n"] += 1
            if appels["n"] <= nb_echecs:
                raise Limite(message)
            return type("R", (), {"choices": [type("C", (), {"message": type("M", (), {"content": "{}"})()})()]})()

    class Client:
        def __init__(self, api_key, **_):
            self.chat = type("Chat", (), {"completions": Completions()})()

    monkeypatch.setattr(svc, "Groq", Client)
    monkeypatch.setattr(svc, "get_llm_config", lambda: {"document_audit_llm": {"x": {"model": "m", "temperature": 0}}})
    monkeypatch.setenv("GROQ_API_KEY", "k")
    pauses = []
    monkeypatch.setattr(svc.time, "sleep", lambda s: pauses.append(s))
    return appels, pauses


def test_une_limite_journaliere_echoue_tout_de_suite_sans_dormir(monkeypatch):
    appels, pauses = _client_qui_echoue(
        monkeypatch, "tokens per day (TPD) ... Please try again in 5m32.64s.", nb_echecs=99)
    with pytest.raises(Limite):
        svc.fabriquer_appel_llm("x")("s", "u")
    assert appels["n"] == 1 and pauses == [], "un seul essai, aucune attente inutile"


def test_une_limite_courte_est_reessayee_apres_attente(monkeypatch):
    appels, pauses = _client_qui_echoue(
        monkeypatch, "tokens per minute (TPM) ... Please try again in 8s.", nb_echecs=2)
    assert svc.fabriquer_appel_llm("x")("s", "u") == "{}"
    assert appels["n"] == 3 and pauses == [10, 20]


def test_une_limite_sans_indication_suit_le_calendrier_puis_remonte(monkeypatch):
    appels, pauses = _client_qui_echoue(monkeypatch, "429 sans détail", nb_echecs=99)
    with pytest.raises(Limite):
        svc.fabriquer_appel_llm("x")("s", "u")
    assert pauses == list(svc.ATTENTES_429) and appels["n"] == len(svc.ATTENTES_429) + 1
