"""Compteur de jetons : ce que le fournisseur a réellement compté (champ `usage`)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from backend.entrepreneur.services import document_audit_llm_service as svc  # noqa: E402


class Limite(Exception):
    status_code = 429


def _brancher(monkeypatch, reponses):
    """Faux client Groq : chaque appel consomme le prochain élément (exception ou usage)."""
    file = list(reponses)

    class Completions:
        def create(self, **_):
            suivant = file.pop(0)
            if isinstance(suivant, Exception):
                raise suivant
            reponse = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))])
            if suivant != "sans_usage":
                reponse.usage = SimpleNamespace(prompt_tokens=suivant[0], completion_tokens=suivant[1])
            return reponse

    class Client:
        def __init__(self, api_key, **_):
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setattr(svc, "Groq", Client)
    monkeypatch.setattr(svc, "get_llm_config", lambda: {"document_audit_llm": {"x": {"model": "m", "temperature": 0}}})
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(svc.time, "sleep", lambda s: None)


def test_les_jetons_de_chaque_appel_sont_additionnes(monkeypatch):
    _brancher(monkeypatch, [(5000, 800), (6000, 1200)])
    compteur = svc.CompteurJetons()
    appel = svc.fabriquer_appel_llm("x", compteur)
    appel("s", "u")
    appel("s", "u")
    assert (compteur.appels, compteur.entree, compteur.sortie, compteur.total) == (2, 11000, 2000, 13000)
    assert compteur.sans_mesure == 0


def test_une_reponse_sans_usage_est_comptee_comme_non_mesuree(monkeypatch):
    _brancher(monkeypatch, ["sans_usage", (100, 10)])
    compteur = svc.CompteurJetons()
    appel = svc.fabriquer_appel_llm("x", compteur)
    appel("s", "u")
    appel("s", "u")
    assert compteur.appels == 2 and compteur.sans_mesure == 1
    assert compteur.total == 110, "le total est un minimum : l'appel non mesuré compte pour 0"


def test_une_reprise_apres_429_ne_compte_que_l_appel_reussi(monkeypatch):
    _brancher(monkeypatch, [Limite("tokens per minute ... try again in 8s"), (700, 50)])
    compteur = svc.CompteurJetons()
    svc.fabriquer_appel_llm("x", compteur)("s", "u")
    assert (compteur.appels, compteur.total) == (1, 750)


def test_sans_compteur_rien_ne_change(monkeypatch):
    _brancher(monkeypatch, [(1, 1)])
    assert svc.fabriquer_appel_llm("x")("s", "u") == "{}"


@pytest.mark.parametrize("usage", [None, SimpleNamespace(prompt_tokens=None, completion_tokens=3),
                                   SimpleNamespace(prompt_tokens="12", completion_tokens=3)])
def test_un_usage_incomplet_ou_mal_forme_n_est_pas_additionne(usage):
    compteur = svc.CompteurJetons()
    compteur.enregistrer(usage)
    assert compteur.total == 0 and compteur.sans_mesure == 1
