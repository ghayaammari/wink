"""Orchestrateur, second temps : `auditer_llm` (contrôles LLM sur le même rapport).

Faux client LLM, aucun réseau, aucune base.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

from agents.document_audit_agent import document_audit_agent as agent  # noqa: E402
from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit  # noqa: E402
from agents.document_audit_agent.llm_commun import ReponseLLMInvalide  # noqa: E402

OBLIGATIONS = [
    {"obligation": "La dénomination sociale", "base_legale": "C. com. L210-2"},
    {"obligation": "Les modalités de nomination du président", "base_legale": "C. com. L227-6"},
]


def contexte(document_type="statuts", obligations=None):
    bloc = BlocAudite(ordre=1, libelle="a", type_bloc="article", titre="Article 1",
                      texte="La société est dénommée Wink.", page_debut=1, code_section="s1",
                      code_clause=None, article_reference=None, numero_affiche=None)
    return ContexteAudit(document_version_id="v1", document_type=document_type, version_number=1,
                         instance=SimpleNamespace(), blocs=[bloc],
                         obligations=OBLIGATIONS if obligations is None else obligations)


def faux_llm(couvertes):
    def appel(systeme, utilisateur):
        donnees = json.loads(utilisateur)
        if "articles" in donnees:
            return json.dumps({"obligations": [{"id": i, "couverte": True, "code_section": "s1",
                                                 "citation": "La société est dénommée Wink."}
                                                for i in couvertes]})
        return json.dumps({"jugements": [
            {"id": o["id"], "message_court": "Mention absente", "message": "Non traitée dans le texte.",
             "gravite": "important", "confiance": "moyenne", "incertitude": "peut figurer ailleurs"}
            for o in donnees["obligations_manquantes"]]})
    return appel


def premier_temps(ctx):
    return agent.auditer(ctx, finaliser=not agent.a_des_controles_llm(ctx.document_type))


def entree_c01(rapport):
    return next(p for p in rapport.perimetre if p.code_controle == "C-01")


def test_le_premier_temps_laisse_le_rapport_en_cours_quand_des_controles_llm_suivent():
    rapport = premier_temps(contexte())
    assert rapport.statut == "en_cours"
    assert all(p.code_controle != "C-01" for p in rapport.perimetre), "C-01 n'a pas encore tourné"


def test_le_pacte_n_a_aucun_controle_llm_et_se_clot_au_premier_temps():
    ctx = contexte("pacte_fondateurs")
    assert agent.a_des_controles_llm("pacte_fondateurs") is False
    rapport = premier_temps(ctx)
    assert rapport.statut in ("termine", "partiel")
    assert agent.auditer_llm(ctx, rapport) == []
    assert all(p.code_controle != "C-01" for p in rapport.perimetre)


def test_le_second_temps_ajoute_c01_au_meme_rapport_et_le_clot():
    ctx = contexte()
    rapport = premier_temps(ctx)
    avant = len(rapport.anomalies)
    ctx.appel_llm = faux_llm(couvertes=[0])
    nouvelles = agent.auditer_llm(ctx, rapport)
    assert [a.code for a in nouvelles] == ["obligation_manquante"]
    assert rapport.anomalies[avant:] == nouvelles
    assert entree_c01(rapport).statut == "avec_anomalies" and entree_c01(rapport).nb_anomalies == 1
    assert rapport.statut in ("termine", "partiel") and rapport.statut != "en_cours"
    assert rapport.incoherences() == [], rapport.incoherences()


def test_c01_sans_anomalie_est_dit_sans_anomalie():
    ctx = contexte()
    rapport = premier_temps(ctx)
    ctx.appel_llm = faux_llm(couvertes=[0, 1])
    assert agent.auditer_llm(ctx, rapport) == []
    assert entree_c01(rapport).statut == "sans_anomalie"


def test_sans_client_llm_c01_est_non_effectue_et_jamais_sans_anomalie():
    ctx = contexte()
    rapport = premier_temps(ctx)
    agent.auditer_llm(ctx, rapport)
    entree = entree_c01(rapport)
    assert entree.statut == "non_effectue" and "n'a pas été vérifiée" in entree.detail
    assert rapport.statut == "partiel"


def test_sans_obligations_c01_est_non_effectue():
    ctx = contexte(obligations=[])
    ctx.appel_llm = faux_llm([])
    rapport = premier_temps(ctx)
    agent.auditer_llm(ctx, rapport)
    assert entree_c01(rapport).statut == "non_effectue"


def test_limite_de_debit_donne_un_motif_lisible_sans_texte_du_fournisseur():
    class Limite(Exception):
        status_code = 429

    ctx = contexte()
    rapport = premier_temps(ctx)

    def fabrique(nom):
        def appel(s, u):
            raise Limite("Rate limit reached in organization org_SECRET on tokens per minute")
        return appel

    agent.auditer_llm(ctx, rapport, fabrique)
    entree = entree_c01(rapport)
    assert entree.statut == "non_effectue"
    assert "Limite d'utilisation" in entree.detail and "org_SECRET" not in entree.detail
    assert rapport.statut == "partiel"


def test_reponse_invalide_et_erreur_inconnue_ont_chacune_leur_motif():
    assert "inexploitable" in agent.detail_echec_llm(ReponseLLMInvalide("json"))
    assert "indisponible" in agent.detail_echec_llm(RuntimeError("boom secret"))
    assert "secret" not in agent.detail_echec_llm(RuntimeError("boom secret"))


def test_la_fabrique_recoit_le_nom_du_controle():
    vus = []
    ctx = contexte()
    rapport = premier_temps(ctx)

    def fabrique(nom):
        vus.append(nom)
        return faux_llm([0, 1])

    agent.auditer_llm(ctx, rapport, fabrique)
    assert vus == ["completude_obligations", "contradictions_clauses"]


def test_une_fabrique_qui_leve_ne_fait_pas_tomber_l_audit():
    ctx = contexte()
    rapport = premier_temps(ctx)
    sync_avant = list(rapport.anomalies)

    def fabrique(nom):
        raise RuntimeError("GROQ_API_KEY manquant")

    agent.auditer_llm(ctx, rapport, fabrique)
    assert entree_c01(rapport).statut == "non_effectue"
    assert rapport.anomalies == sync_avant, "les résultats rapides sont conservés"
