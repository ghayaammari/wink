"""C-01 `completude_obligations` (famille LEG) : faux client LLM, aucun réseau."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit  # noqa: E402
from agents.document_audit_agent.llm_commun import CacheMemoire, ReponseLLMInvalide  # noqa: E402
from agents.document_audit_agent.tools import completude_obligations as c01  # noqa: E402

OBLIGATIONS = [
    {"obligation": "La dénomination sociale", "base_legale": "C. com. L210-2"},
    {"obligation": "Les modalités de nomination du président", "base_legale": "C. com. L227-6"},
]


def bloc(ordre, code):
    return BlocAudite(ordre=ordre, libelle=code, type_bloc="article", titre=f"Article {ordre}",
                      texte=f"texte de l'article {ordre}", page_debut=1, code_section=code, code_clause=None,
                      article_reference=None, numero_affiche=None)


def ctx(nb_blocs=3, obligations=None, appel=True, cache=None, doc="statuts"):
    c = ContexteAudit(document_version_id="v1", document_type=doc, version_number=1,
                      instance=SimpleNamespace(), blocs=[bloc(i, f"s{i}") for i in range(1, nb_blocs + 1)],
                      obligations=OBLIGATIONS if obligations is None else obligations)
    c.cache_llm = cache
    if appel:
        c.appel_llm = FauxLLM()
    return c


class FauxLLM:
    """Répond selon `couvertes` (ids couverts par lot) et `jugements`."""

    def __init__(self, couvertes_par_lot=None, jugements=None):
        self.appels = []
        self.couvertes_par_lot = couvertes_par_lot or []
        self.jugements = jugements
        self._lot = 0

    def __call__(self, systeme, utilisateur):
        donnees = json.loads(utilisateur)
        self.appels.append(donnees)
        if "articles" in donnees:
            ids = self.couvertes_par_lot[self._lot] if self._lot < len(self.couvertes_par_lot) else []
            self._lot += 1
            premier = donnees["articles"][0]
            return json.dumps({"obligations": [
                {"id": i, "couverte": True, "code_section": premier["code_section"],
                 "citation": premier["texte"]} for i in ids]})
        manquantes = [o["id"] for o in donnees["obligations_manquantes"]]
        liste = self.jugements if self.jugements is not None else [
            {"id": i, "message_court": "Mention absente", "message": "Le texte fourni ne traite pas ce point.",
             "gravite": "bloquant", "confiance": "moyenne", "incertitude": "peut figurer ailleurs"}
            for i in manquantes]
        return json.dumps({"jugements": liste})


def avec(faux, **kw):
    c = ctx(**kw)
    c.appel_llm = faux
    return c


def test_tout_couvert_ne_produit_rien_et_n_appelle_pas_la_gravite():
    faux = FauxLLM(couvertes_par_lot=[[0, 1]])
    assert c01.executer(avec(faux)) == []
    assert len(faux.appels) == 1, "1 lot, pas d'appel de gravité"


def test_une_obligation_couverte_dans_un_lot_suffit_meme_si_un_autre_lot_ne_la_couvre_pas():
    faux = FauxLLM(couvertes_par_lot=[[0], [1]])
    assert c01.executer(avec(faux, nb_blocs=7)) == []
    assert len(faux.appels) == 2, "7 blocs = 2 lots de 5 max, aucun appel de gravité"


def test_une_obligation_manquante_donne_une_anomalie_leg_du_modele():
    faux = FauxLLM(couvertes_par_lot=[[0]])
    [a] = c01.executer(avec(faux))
    assert a.code == "obligation_manquante" and a.famille == "LEG" and a.source == "llm"
    assert a.code_controle == "C-01" and a.gravite == "bloquant"
    assert a.base_legale == "C. com. L227-6" and a.champ.startswith("obligation:")
    assert a.confiance == "moyenne" and a.incertitude
    assert len(faux.appels) == 2, "1 lot + 1 appel de gravité"


def test_deux_obligations_manquantes_ont_des_cles_de_base_distinctes():
    """Régression 2026-10-05 : même `(code, cible, champ)` pour deux obligations manquantes =
    `UniqueViolation` sur `uq_doc_audit_anon`, et toute la 2e phase de l'audit perdue."""
    faux = FauxLLM(couvertes_par_lot=[[]])
    anomalies = c01.executer(avec(faux))
    assert len(anomalies) == 2
    cles = {(a.code, a.cible, a.champ) for a in anomalies}
    assert len(cles) == 2


def test_le_champ_d_une_obligation_ne_depend_pas_de_son_rang():
    inverse = list(reversed(OBLIGATIONS))
    a = c01.executer(avec(FauxLLM(couvertes_par_lot=[[]]), obligations=OBLIGATIONS))
    b = c01.executer(avec(FauxLLM(couvertes_par_lot=[[]]), obligations=inverse))
    assert {x.champ for x in a} == {x.champ for x in b}


def test_l_appel_de_gravite_ne_porte_que_les_obligations_manquantes():
    faux = FauxLLM(couvertes_par_lot=[[0]])
    c01.executer(avec(faux))
    assert [o["id"] for o in faux.appels[-1]["obligations_manquantes"]] == [1]


def test_un_id_invente_par_le_modele_est_ignore():
    class Faux(FauxLLM):
        def __call__(self, s, u):
            d = json.loads(u)
            if "articles" in d:
                return json.dumps({"obligations": [{"id": 99, "couverte": True, "code_section": "s1"}]})
            return super().__call__(s, u)

    anomalies = c01.executer(avec(Faux()))
    assert len(anomalies) == 2, "l'id 99 n'a couvert aucune obligation réelle"


def test_sans_jugement_exploitable_l_absence_est_quand_meme_signalee_avec_repli():
    faux = FauxLLM(couvertes_par_lot=[[0]], jugements=[{"id": 1, "gravite": "critique"}])
    [a] = c01.executer(avec(faux))
    assert a.gravite == "important", "repli : la table ne porte pas de gravité"
    assert a.confiance == "faible" and "Justification non obtenue" in a.incertitude


def test_le_cache_evite_tout_rappel_au_second_audit():
    cache = CacheMemoire()
    f1 = FauxLLM(couvertes_par_lot=[[0]])
    r1 = c01.executer(avec(f1, cache=cache))
    f2 = FauxLLM(couvertes_par_lot=[[0]])
    r2 = c01.executer(avec(f2, cache=cache))
    assert f2.appels == [], "second audit : zéro appel LLM"
    assert [(a.message, a.gravite) for a in r1] == [(a.message, a.gravite) for a in r2]


def test_un_changement_de_version_de_prompt_invalide_le_cache(monkeypatch):
    cache = CacheMemoire()
    c01.executer(avec(FauxLLM(couvertes_par_lot=[[0]]), cache=cache))
    monkeypatch.setattr(c01, "VERSION_PROMPT", "autre")
    f = FauxLLM(couvertes_par_lot=[[0]])
    c01.executer(avec(f, cache=cache))
    assert f.appels, "nouveau prompt : le cache n'est pas relu"


def test_un_changement_des_obligations_invalide_le_cache():
    cache = CacheMemoire()
    c01.executer(avec(FauxLLM(couvertes_par_lot=[[0]]), cache=cache))
    f = FauxLLM(couvertes_par_lot=[[0]])
    c01.executer(avec(f, cache=cache, obligations=OBLIGATIONS[:1]))
    assert f.appels


def test_sans_obligations_ou_sans_llm_on_s_abstient_et_on_le_dit():
    assert c01.executer(ctx(obligations=[])) == []
    assert "Aucune obligation" in c01.note_perimetre(ctx(obligations=[]))
    sans = ctx(appel=False)
    assert c01.executer(sans) == [] and "modèle de langage" in c01.note_perimetre(sans)
    assert c01.note_perimetre(ctx()) is None


def test_le_pacte_n_est_jamais_controle():
    faux = FauxLLM()
    assert c01.executer(avec(faux, doc="pacte_fondateurs")) == [] and faux.appels == []
    assert c01.note_perimetre(ctx(doc="pacte_fondateurs")) is None


def test_une_reponse_de_lot_malformee_remonte_pour_que_le_runner_declare_non_effectue():
    def faux(s, u):
        return "pas du json"

    with pytest.raises(ReponseLLMInvalide):
        c01.executer(avec(faux))


def test_l_anomalie_ne_contient_pas_de_verdict_global():
    [a] = c01.executer(avec(FauxLLM(couvertes_par_lot=[[0]])))
    assert not a.a_un_verdict()


def test_la_confiance_haute_du_modele_est_plafonnee_a_moyenne():
    """Spec 5.1 : LEG n'a jamais `confiance='haute'` — constaté sur de vrais statuts."""
    jugements = [{"id": 1, "message_court": "Mention absente", "message": "Non traitée dans le texte.",
                  "gravite": "important", "confiance": "haute", "incertitude": "peut figurer ailleurs"}]
    [a] = c01.executer(avec(FauxLLM(couvertes_par_lot=[[0]], jugements=jugements)))
    assert a.confiance == "moyenne"
    assert a.incoherences() == []


def test_un_jugement_sans_incertitude_recoit_l_incertitude_par_defaut():
    jugements = [{"id": 1, "message_court": "Mention absente", "message": "Non traitée dans le texte.",
                  "gravite": "important", "confiance": "moyenne"}]
    [a] = c01.executer(avec(FauxLLM(couvertes_par_lot=[[0]], jugements=jugements)))
    assert a.incertitude and a.incoherences() == []


# ---- citation obligatoire vérifiée par le code -----------------------------------------

def _lot_reponse(entrees):
    def faux(systeme, utilisateur):
        d = json.loads(utilisateur)
        if "articles" in d:
            return json.dumps({"obligations": entrees})
        return json.dumps({"jugements": [
            {"id": o["id"], "message_court": "Mention absente", "message": "Non traitée.",
             "gravite": "important", "confiance": "moyenne", "incertitude": "peut figurer ailleurs"}
            for o in d["obligations_manquantes"]]})
    return faux


def _manquantes(entrees):
    return sorted(a.base_legale for a in c01.executer(avec(_lot_reponse(entrees))))


def test_couverte_sans_citation_n_est_pas_couverte():
    entrees = [{"id": 0, "couverte": True, "code_section": "s1"},
               {"id": 1, "couverte": True, "code_section": "s1", "citation": None}]
    assert len(_manquantes(entrees)) == 2


def test_citation_inventee_est_refusee():
    entrees = [{"id": 0, "couverte": True, "code_section": "s1",
                "citation": "La société a pour dénomination sociale Wink SAS"},
               {"id": 1, "couverte": True, "code_section": "s1", "citation": "texte de l'article 1"}]
    assert _manquantes(entrees) == ["C. com. L210-2"], "0 inventée refusée, 1 réellement citée acceptée"


def test_citation_trop_courte_est_refusee():
    entrees = [{"id": 0, "couverte": True, "code_section": "s1", "citation": "l'article 1"},
               {"id": 1, "couverte": True, "code_section": "s1", "citation": "texte de l'article 1"}]
    assert _manquantes(entrees) == ["C. com. L210-2"]


def test_citation_tolerante_a_la_casse_aux_accents_et_aux_espaces():
    entrees = [{"id": i, "couverte": True, "code_section": "s1", "citation": "  TEXTE de  l’Article 1 "}
               for i in (0, 1)]
    assert _manquantes(entrees) == []


def test_mauvais_code_section_mais_phrase_reelle_du_lot_est_acceptee():
    entrees = [{"id": i, "couverte": True, "code_section": "s99", "citation": "texte de l'article 2"}
               for i in (0, 1)]
    assert _manquantes(entrees) == []


def test_citation_d_un_article_hors_du_lot_est_refusee():
    # 7 blocs = lots (1..5) et (6..7) : le lot 1 ne peut pas citer l'article 6
    seul = [{"id": i, "couverte": True, "code_section": "s6", "citation": "texte de l'article 6"}
            for i in (0, 1)]
    c = avec(_lot_reponse(seul), nb_blocs=7)
    # le lot 2 cite bien l'article 6 ; le lot 1 aussi mais sans pouvoir le trouver
    assert c01.executer(c) == [], "couvert via le lot 2, où l'article 6 existe"
    assert c01.citation_verifiee("texte de l'article 6", "s6", c.blocs[:5]) is False


# ---- mots collés du PDF, et diagnostic des citations refusées ---------------------------

def _ctx_texte(texte):
    c = ctx(nb_blocs=1)
    c.blocs[0].texte = texte
    return c


def test_mots_colles_du_pdf_ne_font_pas_refuser_une_citation_correcte():
    """Le PDF donne « sous réservedes pouvoirs » ; le modèle recopie « sous réserve des pouvoirs »."""
    c = _ctx_texte("Le Président agit sous réservedes pouvoirs attribués aux associés.")
    assert c01.citation_verifiee("sous réserve des pouvoirs attribués aux associés", "s1", c.blocs)


def test_citation_de_moins_de_15_caracteres_sans_espaces_est_refusee():
    c = _ctx_texte("La durée de la société est de 99 ans.")
    assert not c01.citation_verifiee("la durée", "s1", c.blocs)


def test_le_detail_garde_les_citations_refusees_et_la_citation_acceptee():
    entrees = [{"id": 0, "couverte": True, "code_section": "s1", "citation": "phrase totalement inventée ici"},
               {"id": 1, "couverte": True, "code_section": "s1", "citation": "texte de l'article 1"}]
    r = c01.evaluer_couverture_detaillee(avec(_lot_reponse(entrees)))
    assert r.couvertes == {1: "s1"} and r.citations == {1: "texte de l'article 1"}
    assert r.refusees == {0: [("s1", "phrase totalement inventée ici")]}


def test_couverte_sans_citation_est_listee_comme_refusee_avec_citation_none():
    r = c01.evaluer_couverture_detaillee(avec(_lot_reponse([{"id": 0, "couverte": True, "code_section": "s1"}])))
    assert r.couvertes == {} and r.refusees == {0: [("s1", None)]}


def test_evaluer_couverture_reste_le_dictionnaire_simple():
    entrees = [{"id": 1, "couverte": True, "code_section": "s1", "citation": "texte de l'article 1"}]
    assert c01.evaluer_couverture(avec(_lot_reponse(entrees))) == {1: "s1"}
