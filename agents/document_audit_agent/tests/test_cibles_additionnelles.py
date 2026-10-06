"""`cibles_additionnelles` et `regle_resolution` — service 1.1.17, C-11 (INT-3).

Une contradiction cite au moins deux blocs : `cible` est le principal, les autres
vont dans `cibles_additionnelles`. Ces tests couvrent l'objet, la conversion vers
la ligne de base et vers l'API ; l'écriture réelle en base se vérifie dans
`test_persistance.py` (qui demande une base).
"""
import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost/x")

from agents.document_audit_agent.anomalie import (  # noqa: E402
    CIBLE_ARTICLE,
    FAMILLE_INT,
    SOURCE_LLM,
    Anomalie,
)
from backend.entrepreneur.schemas.document_audit_schemas import cibles_additionnelles_read as _cibles_additionnelles_read  # noqa: E402
from backend.entrepreneur.services.document_audit_service import _ligne  # noqa: E402


def _anomalie(**kw) -> Anomalie:
    base = dict(
        code="contradiction_clauses",
        message_court="Deux clauses se contredisent",
        message="L'article 4 fixe 3 ans, l'article 12 fixe 5 ans.",
        cible_type=CIBLE_ARTICLE,
        cible="art_4",
        famille=FAMILLE_INT,
        code_controle="C-11",
        source=SOURCE_LLM,
        incertitude="Lecture sémantique : peut se tromper.",
    )
    base.update(kw)
    return Anomalie(**base)


CIBLE_12 = {"cible_type": "article", "cible": "art_12", "cible_libelle": "Article 12"}


def test_sans_cibles_additionnelles_rien_ne_change():
    a = _anomalie()
    assert a.cibles_additionnelles is None
    assert a.incoherences() == []


def test_cibles_additionnelles_valides():
    assert _anomalie(cibles_additionnelles=[CIBLE_12]).incoherences() == []


def test_liste_vide_refusee():
    assert any("vide" in m for m in _anomalie(cibles_additionnelles=[]).incoherences())


def test_cible_type_inconnu_refuse():
    a = _anomalie(cibles_additionnelles=[{"cible_type": "nimporte", "cible": "x"}])
    assert any("cible_type" in m for m in a.incoherences())


def test_cible_sans_cible_ni_libelle_refusee():
    a = _anomalie(cibles_additionnelles=[{"cible_type": "article"}])
    assert any("ni cible ni cible_libelle" in m for m in a.incoherences())


def test_la_ligne_de_base_garde_cibles_additionnelles_et_regle_resolution():
    ligne = _ligne(None, None, _anomalie(cibles_additionnelles=[CIBLE_12], regle_resolution="Le spécifique l'emporte."))
    assert ligne.cibles_additionnelles == [CIBLE_12]
    assert ligne.regle_resolution == "Le spécifique l'emporte."


def test_la_ligne_de_base_met_none_sans_cibles_additionnelles():
    ligne = _ligne(None, None, _anomalie())
    assert ligne.cibles_additionnelles is None
    assert ligne.regle_resolution is None


def test_l_api_calcule_est_ouvrable_pour_chaque_cible_additionnelle():
    ligne = _ligne(None, None, _anomalie(cibles_additionnelles=[
        CIBLE_12, {"cible_type": "document", "cible_libelle": "Document"},
    ]))
    lues = _cibles_additionnelles_read(ligne)
    assert [c.est_ouvrable for c in lues] == [True, False]
    assert lues[0].cible == "art_12"


def test_l_api_renvoie_none_sans_cibles_additionnelles():
    assert _cibles_additionnelles_read(_ligne(None, None, _anomalie())) is None
