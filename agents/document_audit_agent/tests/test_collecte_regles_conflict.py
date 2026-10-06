"""Collecte des articles des règles de conflit — service 1.1.17, C-11.

Le téléchargement Légifrance et l'écriture en base ne sont PAS testés ici :
ils se vérifient en lançant le script.
"""
import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost/x")

from backend.shared.knowledge_base.scripts.statuts_sas import collect_legal_texts_regles_conflict as c  # noqa: E402
from scrapers.legifrance.articles_regles_conflict import ARTICLES_CODE_CIVIL, ARTICLES_PAR_ID  # noqa: E402


def test_la_liste_couvre_1188_a_1192_et_1194_par_identifiant():
    assert [a.numero for a in ARTICLES_CODE_CIVIL] == ["1188", "1189", "1190", "1191", "1192"]
    assert [(a.numero, a.legifrance_article_id) for a in ARTICLES_PAR_ID] == [("1194", "LEGIARTI000032041309")]


def test_selection_par_numero_sans_se_soucier_du_format():
    articles = [{"article_numero": "1 188", "texte_brut": "a"}, {"article_numero": "1190", "texte_brut": "b"}]
    assert c.selectionner(articles, "1188")["texte_brut"] == "a"
    assert c.selectionner(articles, "1190")["texte_brut"] == "b"
    assert c.selectionner(articles, "1192") is None
