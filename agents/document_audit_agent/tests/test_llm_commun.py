"""Tests de `llm_commun.py` : schéma, garde-fous, appel JSON, clé de cache.

Aucun réseau, aucune base : le client LLM est un faux.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from agents.document_audit_agent import llm_commun as lc  # noqa: E402

BON = {"message_court": "Mention absente", "message": "Le texte ne dit rien sur X.",
       "gravite": "important", "confiance": "moyenne", "incertitude": "peut figurer ailleurs"}


def test_les_garde_fous_sont_dans_le_prompt_systeme():
    p = lc.construire_prompt_systeme("Tu vérifies la complétude.")
    assert p.startswith("Tu vérifies la complétude.")
    assert "N'invente rien" in p and "liste vide" in p.lower() and "JSON" in p


def test_extraire_json_accepte_les_balises_markdown():
    assert lc.extraire_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert lc.extraire_json("[]") == []


@pytest.mark.parametrize("texte", [None, "", "   ", "pas du json", '{"a": '])
def test_extraire_json_refuse_le_non_decodable(texte):
    with pytest.raises(lc.ReponseLLMInvalide):
        lc.extraire_json(texte)


def test_lire_jugement_valide():
    j = lc.lire_jugement(BON)
    assert j.gravite == "important" and j.confiance == "moyenne" and j.incertitude


def test_lire_jugement_confiance_par_defaut_faible_et_incertitude_vide_none():
    j = lc.lire_jugement({k: v for k, v in BON.items() if k not in ("confiance", "incertitude")})
    assert j.confiance == "faible" and j.incertitude is None


@pytest.mark.parametrize("modif", [
    {"gravite": "critique"}, {"gravite": None}, {"confiance": "certaine"},
    {"message": ""}, {"message_court": "  "},
])
def test_lire_jugement_refuse_un_schema_invalide(modif):
    with pytest.raises(lc.ReponseLLMInvalide):
        lc.lire_jugement({**BON, **modif})


def test_lire_jugement_refuse_un_non_objet():
    with pytest.raises(lc.ReponseLLMInvalide):
        lc.lire_jugement([BON])


def test_appeler_json_reessaie_une_fois_puis_reussit():
    reponses = iter(["n'importe quoi", '{"ok": true}'])
    appels = []

    def faux(systeme, utilisateur):
        appels.append((systeme, utilisateur))
        return next(reponses)

    assert lc.appeler_json(faux, "sys", "usr") == {"ok": True}
    assert len(appels) == 2 and appels[0] == ("sys", "usr")


def test_appeler_json_leve_apres_les_tentatives():
    n = []

    def faux(s, u):
        n.append(1)
        return "toujours faux"

    with pytest.raises(lc.ReponseLLMInvalide):
        lc.appeler_json(faux, "s", "u", tentatives=3)
    assert len(n) == 3


def test_appeler_json_ne_masque_pas_une_erreur_reseau():
    def faux(s, u):
        raise TimeoutError("réseau")

    with pytest.raises(TimeoutError):
        lc.appeler_json(faux, "s", "u")


def test_cle_cache_stable_et_sensible_a_chaque_composant():
    a = lc.cle_cache("v1", "lot-1", "1")
    assert a == lc.cle_cache("v1", "lot-1", "1") and len(a) == 64
    assert a != lc.cle_cache("v2", "lot-1", "1")
    assert a != lc.cle_cache("v1", "lot-2", "1")
    assert a != lc.cle_cache("v1", "lot-1", "2"), "un prompt modifié invalide le cache"
