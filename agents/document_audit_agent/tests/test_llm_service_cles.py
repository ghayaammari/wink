"""Plusieurs clés Groq pour l'agent d'audit (`GROQ_API_KEYS_audit_agent`).

Aucun réseau : un faux client Groq lève ou répond selon la clé qu'on lui a donnée.
Garanties : bascule immédiate sans dormir, pauses mémorisées d'un audit à l'autre, sommeil
seulement si toutes les clés sont en pause, abandon si toutes sont en limite journalière,
aucune clé écrite dans les journaux, reprise des pannes passagères.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from agents.shared.groq_runtime.key_pool import get_api_keys_from_variable  # noqa: E402
from backend.entrepreneur.services import document_audit_llm_service as svc  # noqa: E402

TPM = "tokens per minute (TPM) ... Please try again in 8s."
TPD = "tokens per day (TPD) ... Please try again in 5m32.64s."


class Limite(Exception):
    status_code = 429


class Panne(Exception):
    status_code = 503


def brancher(monkeypatch, cles, comportements):
    """`comportements[cle]` : liste d'exceptions ou de None (succès), consommée appel par appel.
    Renvoie (appels_par_cle, pauses, clients_crees)."""
    appels, pauses, crees = [], [], []
    files = {c: list(v) for c, v in comportements.items()}

    class Completions:
        def __init__(self, cle):
            self.cle = cle

        def create(self, **_):
            appels.append(self.cle)
            suite = files.get(self.cle, [None])
            suivant = suite.pop(0) if suite else None
            if isinstance(suivant, Exception):
                raise suivant
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": 1}'))])

    class Client:
        def __init__(self, api_key, **kw):
            crees.append((api_key, kw))
            self.chat = SimpleNamespace(completions=Completions(api_key))

    monkeypatch.setattr(svc, "Groq", Client)
    monkeypatch.setattr(svc, "get_llm_config", lambda: {"document_audit_llm": {"x": {"model": "m", "temperature": 0}}})
    monkeypatch.setenv(svc.VARIABLE_CLES, ",".join(cles))
    monkeypatch.setattr(svc.time, "sleep", lambda s: pauses.append(s))
    return appels, pauses, crees


# ------------------------------------------------------------------ lecture de la variable


@pytest.mark.parametrize("brut, attendu", [
    ("a,b,c,d", ["a", "b", "c", "d"]),
    (" a , b ;c\nd ", ["a", "b", "c", "d"]),
    ('"a","b"', ["a", "b"]),
    ("a,a,b", ["a", "b"]),
    ("", []),
    (",, ,", []),
])
def test_lecture_de_la_variable(monkeypatch, brut, attendu):
    monkeypatch.setenv("V", brut)
    assert get_api_keys_from_variable("V") == attendu


def test_variable_absente_donne_une_liste_vide(monkeypatch):
    monkeypatch.delenv("V", raising=False)
    assert get_api_keys_from_variable("V") == []


def test_sans_la_variable_on_retombe_sur_groq_api_key(monkeypatch):
    appels, _, _ = brancher(monkeypatch, [], {})
    monkeypatch.delenv(svc.VARIABLE_CLES)
    monkeypatch.setenv("GROQ_API_KEY", "seule")
    svc.fabriquer_appel_llm("x")("s", "u")
    assert appels == ["seule"]


def test_aucune_cle_est_une_erreur_claire(monkeypatch):
    brancher(monkeypatch, [], {})
    monkeypatch.delenv(svc.VARIABLE_CLES)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(svc.AppelLLMError, match="GROQ_API_KEYS_audit_agent"):
        svc.fabriquer_appel_llm("x")


# ------------------------------------------------------------------------- la bascule


def test_une_limite_bascule_tout_de_suite_sur_la_cle_suivante_sans_dormir(monkeypatch):
    appels, pauses, _ = brancher(monkeypatch, ["k1", "k2"], {"k1": [Limite(TPM)]})
    assert svc.fabriquer_appel_llm("x")("s", "u") == '{"ok": 1}'
    assert appels == ["k1", "k2"] and pauses == []


def test_la_pause_d_une_cle_est_memorisee_d_un_audit_a_l_autre(monkeypatch):
    appels, _, _ = brancher(monkeypatch, ["k1", "k2"], {"k1": [Limite(TPD)]})
    svc.fabriquer_appel_llm("x")("s", "u")           # k1 épuisée (journalier), k2 répond
    appels.clear()
    suivant = svc.fabriquer_appel_llm("x")           # un autre audit, même processus
    suivant("s", "u")
    suivant("s", "u")
    assert "k1" not in appels, "la clé épuisée ne doit pas être réessayée"


def test_les_quatre_cles_s_enchainent(monkeypatch):
    appels, pauses, _ = brancher(
        monkeypatch, ["k1", "k2", "k3", "k4"],
        {"k1": [Limite(TPD)], "k2": [Limite(TPD)], "k3": [Limite(TPD)]})
    assert svc.fabriquer_appel_llm("x")("s", "u") == '{"ok": 1}'
    assert appels[-1] == "k4" and pauses == []


def test_toutes_les_cles_en_limite_courte_dorment_puis_reprennent(monkeypatch):
    appels, pauses, _ = brancher(monkeypatch, ["k1", "k2"], {"k1": [Limite(TPM)], "k2": [Limite(TPM)]})
    assert svc.fabriquer_appel_llm("x")("s", "u") == '{"ok": 1}'
    assert pauses == [10], "une seule attente, pas une par clé"


def test_toutes_les_cles_en_limite_journaliere_echouent_sans_dormir(monkeypatch):
    appels, pauses, _ = brancher(
        monkeypatch, ["k1", "k2"], {"k1": [Limite(TPD)] * 9, "k2": [Limite(TPD)] * 9})
    with pytest.raises(Limite):
        svc.fabriquer_appel_llm("x")("s", "u")
    assert pauses == [] and len(appels) == 2


def test_une_autre_erreur_n_est_pas_une_raison_de_changer_de_cle(monkeypatch):
    appels, pauses, _ = brancher(monkeypatch, ["k1", "k2"], {"k1": [ValueError("boum")]})
    with pytest.raises(ValueError):
        svc.fabriquer_appel_llm("x")("s", "u")
    assert appels == ["k1"] and pauses == []


# ---------------------------------------------------------------------- ce qui entoure


def test_le_client_est_cree_sans_reprise_du_sdk(monkeypatch):
    _, _, crees = brancher(monkeypatch, ["k1", "k2"], {})
    svc.fabriquer_appel_llm("x")("s", "u")
    assert crees and all(kw.get("max_retries") == 0 for _, kw in crees)


def test_une_panne_passagere_est_reprise_apres_une_courte_pause(monkeypatch):
    appels, pauses, _ = brancher(monkeypatch, ["k1", "k2"], {"k1": [Panne("503")]})
    assert svc.fabriquer_appel_llm("x")("s", "u") == '{"ok": 1}'
    assert len(appels) == 2 and pauses == [svc.PAUSE_TRANSITOIRE]


def test_une_panne_persistante_remonte_apres_deux_reprises(monkeypatch):
    appels, _, _ = brancher(monkeypatch, ["k1"], {"k1": [Panne("503")] * 9})
    with pytest.raises(Panne):
        svc.fabriquer_appel_llm("x")("s", "u")
    assert len(appels) == 1 + svc.MAX_TRANSITOIRES


def test_aucune_cle_n_apparait_dans_les_journaux(monkeypatch, caplog):
    brancher(monkeypatch, ["gsk_SECRET_1", "gsk_SECRET_2"], {"gsk_SECRET_1": [Limite(TPM)]})
    with caplog.at_level(logging.INFO):
        svc.fabriquer_appel_llm("x")("s", "u")
    assert "bascule" in caplog.text and "gsk_SECRET" not in caplog.text


def test_le_compteur_de_jetons_marche_toujours_avec_la_bascule(monkeypatch):
    brancher(monkeypatch, ["k1", "k2"], {"k1": [Limite(TPM)]})
    compteur = svc.CompteurJetons()
    svc.fabriquer_appel_llm("x", compteur)("s", "u")
    assert compteur.appels == 1
