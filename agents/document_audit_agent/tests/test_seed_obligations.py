"""Seed `obligations_documentaire` — service 1.1.17, validation du fichier de données.

L'écriture en base (upsert PostgreSQL) n'est PAS testée ici : elle se vérifie
en lançant le seed.
"""
import json
import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost/x")

import pytest  # noqa: E402

from backend.shared.knowledge_base.scripts.statuts_sas import seed_obligations_documentaire as seed  # noqa: E402


def test_le_fichier_reel_est_valide():
    document_type, obligations = seed.lire_fichier()
    assert document_type == "statuts"
    assert len(obligations) == 16


def test_base_legale_est_calculee_depuis_les_sources_dans_l_ordre():
    sources = [
        {"code_source": "Code de commerce", "article_numero": "L210-2"},
        {"code_source": "Code civil", "article_numero": "1835"},
        {"code_source": "Code civil", "article_numero": "1838"},
    ]
    assert seed.formater_base_legale(sources) == "C. com. L210-2 ; C. civ. 1835 ; C. civ. 1838"


def ecrire(tmp_path, contenu):
    chemin = tmp_path / "o.json"
    chemin.write_text(json.dumps(contenu), encoding="utf-8")
    return chemin


SOURCE = {"code_source": "Code civil", "article_numero": "1838", "extrait_source": "x"}


@pytest.mark.parametrize(
    "contenu",
    [
        {"document_type": "pacte_fondateurs", "obligations": [{"obligation": "a", "sources": [SOURCE]}]},
        {"document_type": "statuts", "obligations": []},
        {"document_type": "statuts", "obligations": [{"obligation": " ", "sources": [SOURCE]}]},
        {"document_type": "statuts", "obligations": [{"obligation": "a", "sources": []}]},
        {"document_type": "statuts", "obligations": [{"obligation": "a", "sources": [SOURCE, SOURCE]}]},
        {"document_type": "statuts", "obligations": [{"obligation": "a", "sources": [{**SOURCE, "extrait_source": ""}]}]},
        {"document_type": "statuts", "obligations": [{"obligation": "a", "sources": [SOURCE]}] * 2},
    ],
)
def test_un_fichier_invalide_est_refuse(tmp_path, contenu):
    with pytest.raises(ValueError):
        seed.lire_fichier(ecrire(tmp_path, contenu))


def test_collecte_selectionne_l_article_par_numero_sans_se_soucier_du_format():
    from backend.shared.knowledge_base.scripts.statuts_sas import collect_legal_texts_obligations_statuts as c

    articles = [{"article_numero": "1835", "texte_brut": "a"}, {"article_numero": "R. 224-2", "texte_brut": "b"}]
    assert c.selectionner(articles, "1835")["texte_brut"] == "a"
    assert c.selectionner(articles, "R224-2")["texte_brut"] == "b"
    assert c.selectionner(articles, "1838") is None


def test_verifier_sources_accepte_le_fichier_reel_contre_les_vrais_textes(monkeypatch):
    """Rejoue le contrôle du seed avec les textes réels relevés en base (fixture)."""
    from pathlib import Path
    from types import SimpleNamespace

    brut = json.loads((Path(__file__).parent / "fixtures" / "textes_legaux_statuts.json").read_text(encoding="utf-8"))
    textes = {k: v for k, v in brut.items() if not k.startswith("_")}

    def faux_get(db, *, code_source, article_numero):
        texte = textes.get(f"{code_source}|{article_numero}")
        return None if texte is None else SimpleNamespace(id=f"{code_source}|{article_numero}", texte_brut=texte,
                                                          statut_contenu="valide_humain")

    monkeypatch.setattr(seed, "get_legal_text", faux_get)
    _, obligations = seed.lire_fichier()
    trouves, erreurs, avertissements = seed.verifier_sources(None, obligations)
    assert erreurs == [] and avertissements == []
    assert len(trouves) == 7

    obligations[0]["sources"][0]["extrait_source"] = "une phrase que la loi ne contient pas"
    _, erreurs, _ = seed.verifier_sources(None, obligations)
    assert len(erreurs) == 1 and "introuvable" in erreurs[0]
