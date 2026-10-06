"""Checklist légale des statuts — service 1.1.17 (C-01).

- le fichier MANUEL est vérifié contre le texte réel des 7 articles (fixture
  relevée dans `legal_texts`) : chaque extrait cité existe vraiment ;
- le module d'extraction LLM est testé avec un FAUX modèle : on prouve la
  vérification, le tri et la consolidation, pas la qualité du vrai modèle (qui ne
  se voit qu'en lançant le script).
"""
import json
import os
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost/x")

import pytest  # noqa: E402

from agents.ingestion import obligations_extraction_service as svc  # noqa: E402
from backend.shared.knowledge_base.scripts.statuts_sas import compare_obligations as cmp  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "textes_legaux_statuts.json"
MANUEL = (
    Path(__file__).resolve().parents[3]
    / "backend/shared/knowledge_base/scripts/data/statuts_sas/obligations_documentaire_manuel.json"
)


@pytest.fixture(scope="module")
def textes():
    brut = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {k: v for k, v in brut.items() if not k.startswith("_")}


@pytest.fixture(scope="module")
def manuel():
    return json.loads(MANUEL.read_text(encoding="utf-8"))


# ------------------------------------------------------------ fichier manuel
def test_chaque_extrait_du_fichier_manuel_existe_dans_son_article(textes, manuel):
    faux = []
    for o in manuel["obligations"]:
        for s in o["sources"]:
            texte = textes.get(f"{s['code_source']}|{s['article_numero']}")
            if texte is None or not svc.verifier_extrait(s["extrait_source"], texte):
                faux.append((o["obligation"][:50], s["article_numero"]))
    assert not faux, f"extraits introuvables : {faux}"


def test_le_fichier_manuel_est_bien_forme(manuel):
    phrases = [o["obligation"] for o in manuel["obligations"]]
    assert len(phrases) == len(set(phrases)), "obligation en double"
    for o in manuel["obligations"]:
        assert o["sources"], f"sans source : {o['obligation']}"
        articles = [(s["code_source"], s["article_numero"]) for s in o["sources"]]
        assert len(articles) == len(set(articles)), f"même article deux fois : {o['obligation']}"


def test_la_duree_a_ses_trois_sources(manuel):
    duree = next(o for o in manuel["obligations"] if "durée" in o["obligation"])
    assert {s["article_numero"] for s in duree["sources"]} == {"L210-2", "1835", "1838"}


# ------------------------------------------------------------- vérification
def test_verifier_extrait_ignore_espaces_et_apostrophes_typographiques():
    assert svc.verifier_extrait("l’objet  social", "Déterminent l'objet\nsocial.")
    assert not svc.verifier_extrait("une phrase inventée", "Déterminent l'objet social.")
    assert not svc.verifier_extrait("", "texte")


def test_les_tirets_insecables_ne_cassent_pas_la_verification():
    assert svc.verifier_extrait("quatre\u2011vingt\u2011dix\u2011neuf ans", "ne peut excéder quatre-vingt-dix-neuf ans")


def test_un_nombre_faux_dans_la_phrase_est_detecte():
    extrait = "La durée de la société ne peut excéder quatre-vingt-dix-neuf ans."
    assert svc.nombres_coherents("Les statuts déterminent la durée, au plus quatre\u2011vingt\u2011dix\u2011neuf ans.", [extrait])
    assert not svc.nombres_coherents("Les statuts déterminent la durée, au plus quatre\u2011vingt\u2011neuf ans.", [extrait])
    assert svc.nombres_coherents("Les statuts fixent une société.", [extrait]), "une phrase sans nombre passe"


# ----------------------------------------------------- extraction, faux modèle
ARTICLE = svc.ArticleSource("Code civil", "1838", "La durée de la société ne peut excéder quatre-vingt-dix-neuf ans.")


def faux_modele(*reponses):
    file = list(reponses)

    def appel(prompt):
        return json.dumps(file.pop(0))

    return appel


def test_un_extrait_invente_est_rejete_par_le_code():
    appel = faux_modele({"obligations": [
        {"obligation": "Les statuts fixent la durée.", "extrait": "La durée de la société ne peut excéder quatre-vingt-dix-neuf ans.", "nature": "obligatoire"},
        {"obligation": "Les statuts fixent le siège.", "extrait": "Le siège doit être en France.", "nature": "obligatoire"},
    ]})
    r = svc.extraire_candidats([ARTICLE], appel)
    assert [c.obligation for c in r.obligatoires] == ["Les statuts fixent la durée."]
    assert len(r.rejetees) == 1 and "introuvable" in r.rejetees[0][1]


def test_un_candidat_avec_un_nombre_faux_est_rejete():
    appel = faux_modele({"obligations": [
        {"obligation": "Les statuts limitent la durée à quatre-vingt-neuf ans.",
         "extrait": "La durée de la société ne peut excéder quatre-vingt-dix-neuf ans.", "nature": "obligatoire"},
    ]})
    r = svc.extraire_candidats([ARTICLE], appel)
    assert not r.obligatoires and "nombre" in r.rejetees[0][1]


def test_une_phrase_de_groupe_au_nombre_faux_revient_a_la_phrase_du_candidat():
    cs = [svc.Candidat("Les statuts limitent la durée à quatre-vingt-dix-neuf ans.",
                       "ne peut excéder quatre-vingt-dix-neuf ans", "obligatoire", "Code civil", "1838")]
    appel = faux_modele({"groupes": [{"obligation": "Les statuts limitent la durée à quatre-vingt-neuf ans.", "indices": [0]}]})
    assert svc.consolider(cs, appel)[0]["obligation"] == cs[0].obligation


def test_conditionnelles_et_facultatives_sont_ecartees_pas_perdues():
    appel = faux_modele({"obligations": [
        {"obligation": "A", "extrait": "La durée de la société", "nature": "conditionnelle"},
        {"obligation": "B", "extrait": "ne peut excéder", "nature": "facultative"},
    ]})
    r = svc.extraire_candidats([ARTICLE], appel)
    assert not r.obligatoires and [c.obligation for c in r.ecartees] == ["A", "B"]


def test_json_invalide_retente_une_fois_puis_leve():
    reponses = iter(["pas du json", "pas du json non plus"])
    with pytest.raises(svc.ExtractionError):
        svc.extraire_candidats([ARTICLE], lambda p: next(reponses))
    reponses = iter(["pas du json", json.dumps({"obligations": []})])
    assert svc.extraire_candidats([ARTICLE], lambda p: next(reponses)).obligatoires == []


def cand(art, texte, extrait="x"):
    return svc.Candidat(texte, extrait, "obligatoire", "Code civil", art)


def test_consolidation_regroupe_et_garde_une_source_par_article():
    cs = [cand("1835", "durée A", "court"), cand("1838", "durée B", "extrait plus long"), cand("1835", "siège")]
    appel = faux_modele({"groupes": [{"obligation": "Les statuts fixent la durée.", "indices": [0, 1]}]})
    res = svc.consolider(cs, appel)
    assert len(res) == 2, "l'oubli du modèle (siège) devient un groupe à part"
    duree = res[0]
    assert {s["article_numero"] for s in duree["sources"]} == {"1835", "1838"}


def test_consolidation_ne_perd_ni_ne_duplique_un_candidat():
    cs = [cand("1835", "a"), cand("1838", "b")]
    appel = faux_modele({"groupes": [
        {"obligation": "G1", "indices": [0, 1]},
        {"obligation": "G2", "indices": [1, 7]},  # 1 déjà pris, 7 n'existe pas
    ]})
    res = svc.consolider(cs, appel)
    assert [o["obligation"] for o in res] == ["G1"]
    assert len(res[0]["sources"]) == 2


def test_consolidation_garde_le_plus_long_extrait_pour_un_meme_article():
    cs = [cand("1835", "a", "court"), cand("1835", "b", "extrait nettement plus long")]
    appel = faux_modele({"groupes": [{"obligation": "G", "indices": [0, 1]}]})
    [o] = svc.consolider(cs, appel)
    assert o["sources"] == [{"code_source": "Code civil", "article_numero": "1835",
                             "extrait_source": "extrait nettement plus long"}]


# ----------------------------------------------------------------- comparaison
def test_deux_obligations_qui_partagent_seulement_un_article_ne_sont_pas_appariees():
    m = [{"obligation": "Les statuts déterminent les modalités de fonctionnement.",
          "sources": [{"code_source": "Code civil", "article_numero": "1835"}]}]
    l = [{"obligation": "Les statuts doivent être établis par écrit.",
          "sources": [{"code_source": "Code civil", "article_numero": "1835"}]}]
    paires, seul_m, seul_l = cmp.apparier(m, l)
    assert paires == [] and seul_m == [0] and seul_l == [0]



def test_apparier_associe_les_obligations_proches_et_isole_les_autres():
    m = [{"obligation": "Les statuts déterminent le siège social.", "sources": [{"code_source": "Code civil", "article_numero": "1835"}]},
         {"obligation": "Les statuts indiquent la forme des actions.", "sources": [{"code_source": "Code de commerce", "article_numero": "R224-2"}]}]
    l = [{"obligation": "Les statuts fixent le siège social de la société.", "sources": [{"code_source": "Code civil", "article_numero": "1835"}]},
         {"obligation": "Les statuts désignent le commissaire aux comptes.", "sources": [{"code_source": "Code de commerce", "article_numero": "L227-9"}]}]
    paires, seul_m, seul_l = cmp.apparier(m, l)
    assert [(i, j) for i, j, _ in paires] == [(0, 0)]
    assert seul_m == [1] and seul_l == [1]
