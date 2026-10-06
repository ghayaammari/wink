"""Seed `regles_conflict` — service 1.1.17, validation de la structure du fichier.

L'écriture en base et la vérification des extraits contre `legal_texts` ne sont
PAS testées ici : elles se vérifient en lançant le seed (`--dry-run`).
"""
import json
import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost/x")

import pytest  # noqa: E402

from backend.shared.knowledge_base.models.regle_conflict import CODES_REGLE_CONFLICT  # noqa: E402
from backend.shared.knowledge_base.scripts.statuts_sas import seed_regles_conflict as seed  # noqa: E402


def _regle(code, sources=None):
    r = {"code_regle": code, "description_regle": f"desc {code}", "exemple": f"ex {code}"}
    if sources is not None:
        r["sources"] = sources
    return r


def _ecrire(tmp_path, regles):
    chemin = tmp_path / "regles.json"
    chemin.write_text(json.dumps({"regles": regles}), encoding="utf-8")
    return chemin


def _toutes(**surcharges):
    return [surcharges.get(c) or _regle(c) for c in CODES_REGLE_CONFLICT]


def test_une_regle_sans_source_est_acceptee(tmp_path):
    regles = seed.lire_fichier(_ecrire(tmp_path, _toutes()))
    assert all(r["sources"] == [] for r in regles)


def test_code_inconnu_refuse(tmp_path):
    with pytest.raises(ValueError, match="inconnu"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes() + [_regle("generalite")]))


def test_regle_manquante_refusee(tmp_path):
    with pytest.raises(ValueError, match="manquante"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes()[:-1]))


def test_doublon_refuse(tmp_path):
    with pytest.raises(ValueError, match="doublon"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes() + [_regle("silence")]))


def test_description_ou_exemple_vide_refuse(tmp_path):
    vide = _regle("silence")
    vide["exemple"] = " "
    with pytest.raises(ValueError, match="exemple"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes(silence=vide)))


def test_source_incomplete_refusee(tmp_path):
    r = _regle("silence", [{"code_source": "Code civil", "article_numero": "1194"}])
    with pytest.raises(ValueError, match="extrait_source"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes(silence=r)))


def test_article_cite_deux_fois_refuse(tmp_path):
    s = {"code_source": "Code civil", "article_numero": "1194", "extrait_source": "x"}
    with pytest.raises(ValueError, match="deux fois"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes(silence=_regle("silence", [s, dict(s)]))))


def test_sources_doit_etre_une_liste(tmp_path):
    r = _regle("silence")
    r["sources"] = "Code civil 1194"
    with pytest.raises(ValueError, match="liste"):
        seed.lire_fichier(_ecrire(tmp_path, _toutes(silence=r)))


def test_base_legale_est_null_sans_source():
    assert (seed.formater_base_legale([]) or None) is None


def test_le_fichier_reel_est_valide():
    regles = seed.lire_fichier()
    assert [r["code_regle"] for r in regles] == list(CODES_REGLE_CONFLICT)


def test_le_fichier_reel_les_articles_cites_sont_ceux_attendus():
    par_code = {r["code_regle"]: r for r in seed.lire_fichier()}
    cites = {c: [s["article_numero"] for s in r["sources"]] for c, r in par_code.items()}
    assert cites == {"specifique": [], "complementaire": ["1189"], "silence": ["1194"], "redaction_ecrit": ["1192"]}
    base = {c: seed.formater_base_legale(r["sources"]) or None for c, r in par_code.items()}
    assert base["specifique"] is None
    assert base["silence"] == "C. civ. 1194"
