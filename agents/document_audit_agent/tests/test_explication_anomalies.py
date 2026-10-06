"""4.B — Tool d'explication : « pourquoi c'est un problème ». Aucun accès base, aucun réseau.

Lancer : python agents/document_audit_agent/tests/test_explication_anomalies.py

Garanties testées :
- seules les anomalies code / INT-OBS / bloquant-important sont éligibles ;
- `message` n'est JAMAIS modifié ;
- générique : 1 appel groupé pour les codes jamais vus, 0 appel ensuite (cache sans document) ;
- au cas : 1 appel groupé pour les bloquants ; repli générique si refusé ;
- le code ALERTE (log) sur chiffre inventé, référence légale, conséquence administrative, verdict, sans jamais supprimer l'explication ;
- toute panne laisse `explication = None`, sans lever ; un 429 arrête les appels suivants.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent import document_audit_agent as agent  # noqa: E402
from agents.document_audit_agent.anomalie import Anomalie  # noqa: E402
from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit  # noqa: E402
from agents.document_audit_agent.llm_commun import CacheMemoire  # noqa: E402
from agents.document_audit_agent.tools import explication_anomalies as expl  # noqa: E402


def anomalie(code="capital_non_renseigne", gravite="important", famille="INT", source="code",
             message="Le capital n'a pas été renseigné.", valeur_actuelle=None, valeur_vivante=None):
    return Anomalie(
        code=code, message_court=f"Titre {code}", message=message, gravite=gravite,
        famille=famille, source=source, code_controle="C-03", champ="capital",
        valeur_actuelle=valeur_actuelle, valeur_vivante=valeur_vivante,
    )


def contexte(appel=None, cache=None, document_type="statuts"):
    bloc = BlocAudite(ordre=1, libelle="a", type_bloc="article", titre="A", texte="t",
                      page_debut=1, code_section="s1", code_clause=None,
                      article_reference=None, numero_affiche=None)
    ctx = ContexteAudit(document_version_id="v1", document_type=document_type, version_number=1,
                        instance=SimpleNamespace(blocs=[]), blocs=[bloc], obligations=[])
    ctx.appel_llm = appel
    ctx.cache_llm = cache
    return ctx


class FauxLLM:
    """Répond d'après la forme de la requête ; compte les appels."""

    def __init__(self, generique=None, cas=None, leve=None):
        self.appels = 0
        self.generique = generique or (lambda code: f"Explication du principe pour {code}.")
        self.cas = cas or (lambda item: "Le montant du document ne correspond pas à celui du projet.")
        self.leve = leve

    def __call__(self, systeme, utilisateur):
        self.appels += 1
        if self.leve:
            raise self.leve
        problemes = json.loads(utilisateur)["problemes"]
        if "id" in problemes[0]:
            return json.dumps({"explications": [
                {"id": p["id"], "explication": self.cas(p)} for p in problemes]})
        return json.dumps({"explications": [
            {"code": p["code"], "explication": self.generique(p["code"])} for p in problemes]})


class Limite(Exception):
    status_code = 429


# --------------------------------------------------------------- éligibilité


def test_seules_les_anomalies_code_int_obs_bloquant_important_sont_eligibles():
    assert expl.eligible(anomalie(gravite="bloquant", famille="OBS"))
    assert expl.eligible(anomalie(gravite="important", famille="INT"))
    assert not expl.eligible(anomalie(gravite="mineur"))
    assert not expl.eligible(anomalie(famille="LEG"))
    assert not expl.eligible(anomalie(source="llm"))


def test_aucune_anomalie_eligible_n_appelle_pas_le_modele():
    llm = FauxLLM()
    r = expl.expliquer(contexte(llm), [anomalie(gravite="mineur"), anomalie(famille="LEG")])
    assert llm.appels == 0 and r.eligibles == 0 and not r.indisponible


# ------------------------------------------------------------------ générique


def test_les_important_partent_dans_un_seul_appel_groupe():
    llm = FauxLLM()
    liste = [anomalie("code_a"), anomalie("code_b"), anomalie("code_a")]
    r = expl.expliquer(contexte(llm), liste)
    assert llm.appels == 1
    assert all(a.explication for a in liste) and r.expliquees == 3


def test_le_message_d_origine_n_est_jamais_modifie():
    a = anomalie(message="Le capital n'a pas été renseigné.")
    expl.expliquer(contexte(FauxLLM()), [a])
    assert a.message == "Le capital n'a pas été renseigné." and a.source == "code"


def test_le_cache_generique_est_partage_entre_documents_et_ne_coute_aucun_appel():
    cache = CacheMemoire()
    premier = FauxLLM()
    expl.expliquer(contexte(premier, cache), [anomalie("code_a")])
    assert premier.appels == 1
    ctx2 = contexte(FauxLLM(), cache)
    ctx2.document_version_id = "AUTRE-DOCUMENT"
    second = ctx2.appel_llm
    a = anomalie("code_a")
    expl.expliquer(ctx2, [a])
    assert second.appels == 0 and a.explication


def test_une_anomalie_deja_expliquee_n_est_pas_retraitee():
    llm = FauxLLM()
    a = anomalie()
    a.explication = "Déjà là."
    expl.expliquer(contexte(llm), [a])
    assert llm.appels == 0 and a.explication == "Déjà là."


# --------------------------------------------------------------------- au cas


def test_un_bloquant_avec_valeurs_recoit_une_explication_adaptee_en_un_appel():
    llm = FauxLLM(cas=lambda p: f"Le document indique {p['valeur_document']} alors que le projet indique {p['valeur_projet']}.")
    b1 = anomalie("capital_diff", gravite="bloquant", valeur_actuelle="10000", valeur_vivante="20000")
    b2 = anomalie("siege_diff", gravite="bloquant", famille="OBS", valeur_actuelle="Paris", valeur_vivante="Lyon")
    expl.expliquer(contexte(llm), [b1, b2])
    assert llm.appels == 1
    assert "10000" in b1.explication and "20000" in b1.explication
    assert "Paris" in b2.explication


def test_un_bloquant_sans_valeur_exploitable_retombe_sur_le_generique():
    llm = FauxLLM()
    b = anomalie("capital_diff", gravite="bloquant")
    expl.expliquer(contexte(llm), [b])
    assert b.explication == "Explication du principe pour capital_diff."


def test_une_explication_au_cas_avec_chiffre_inconnu_est_conservee_et_alertee():
    llm = FauxLLM(cas=lambda p: "Il manque 9900 euros.")  # 9900 n'est pas dans l'entrée
    b = anomalie("capital_diff", gravite="bloquant", valeur_actuelle="10000", valeur_vivante="20000")
    with capter_logs() as lignes:
        expl.expliquer(contexte(llm), [b])
    assert llm.appels == 1 and b.explication == "Il manque 9900 euros."
    assert any("à relire" in m and "9900" in m for m in lignes)


def test_une_explication_au_cas_inexploitable_retombe_sur_le_generique():
    llm = FauxLLM(cas=lambda p: "   ")
    b = anomalie("capital_diff", gravite="bloquant", valeur_actuelle="10000", valeur_vivante="20000")
    expl.expliquer(contexte(llm), [b])
    assert llm.appels == 2 and b.explication == "Explication du principe pour capital_diff."


# ------------------------------------------------- alerter, jamais supprimer


def capter_logs():
    import contextlib
    import logging

    @contextlib.contextmanager
    def cm():
        lignes = []

        class H(logging.Handler):
            def emit(self, record):
                lignes.append(record.getMessage())

        h = H()
        log = logging.getLogger(expl.__name__)
        log.addHandler(h)
        try:
            yield lignes
        finally:
            log.removeHandler(h)

    return cm()


def test_alertes_chiffre_reference_legale_consequence_et_verdict():
    assert "chiffre dans une explication générique" in expl._alertes("Le capital doit faire 10000 euros.", None)
    assert "référence légale" in expl._alertes("Voir l'article L227-1.", "L227-1")
    assert any(a.startswith("conséquence") for a in expl._alertes("Le greffe refusera le dépôt.", None))
    assert expl._alertes("x" * (expl.MAX_CARACTERES + 1), None) == ["trop longue"]
    assert any("absent de l'entrée" in a for a in expl._alertes("Il manque 9900.", "valeur 10000"))


def test_une_bonne_explication_n_a_aucune_alerte():
    assert expl._alertes("Le capital est le produit du nombre d'actions par leur valeur nominale.", None) == []
    assert expl._alertes("Le document indique 10000.", "valeur 10000") == []


def test_seule_une_reponse_vide_est_ecartee():
    assert expl._exploitable("Un texte.") and not expl._exploitable("  ") and not expl._exploitable(None)


def test_une_explication_generique_alertee_est_conservee_et_affichee():
    llm = FauxLLM(generique=lambda code: "Le greffe refusera le dépôt.")
    a = anomalie()
    with capter_logs() as lignes:
        r = expl.expliquer(contexte(llm), [a])
    assert a.explication == "Le greffe refusera le dépôt." and not r.indisponible
    assert any("à relire" in m for m in lignes)


# ---------------------------------------------------------------------- pannes


def test_une_panne_du_modele_ne_leve_pas_et_laisse_le_message():
    a = anomalie()
    r = expl.expliquer(contexte(FauxLLM(leve=RuntimeError("boum"))), [a])
    assert a.explication is None and a.message and r.indisponible


def test_une_limite_de_debit_arrete_les_appels_suivants():
    llm = FauxLLM(leve=Limite("429"))
    b = anomalie("capital_diff", gravite="bloquant", valeur_actuelle="1", valeur_vivante="2")
    i = anomalie("code_i")
    r = expl.expliquer(contexte(llm), [b, i])
    assert llm.appels == 1 and r.indisponible and b.explication is None and i.explication is None


def test_sans_client_llm_rien_n_est_genere_et_c_est_dit():
    a = anomalie()
    r = expl.expliquer(contexte(None), [a])
    assert a.explication is None and r.indisponible


def test_reponse_mal_formee_ne_leve_pas():
    a = anomalie()
    r = expl.expliquer(contexte(lambda s, u: "pas du json"), [a])
    assert a.explication is None and r.indisponible


# -------------------------------------------------------------- orchestrateur


def test_auditer_llm_explique_sans_toucher_au_statut_ni_au_perimetre():
    ctx = contexte(document_type="statuts")
    rapport = agent.auditer(ctx, finaliser=False)
    a = anomalie(message="Message d'origine.")
    rapport.anomalies.append(a)
    llm = FauxLLM()
    agent.auditer_llm(ctx, rapport, lambda nom: llm)
    assert a.explication and a.message == "Message d'origine."
    assert all("expli" not in (p.libelle + p.code_controle).lower() for p in rapport.perimetre)
    assert rapport.incoherences() == [], rapport.incoherences()


def test_auditer_llm_survit_a_une_fabrique_qui_leve():
    ctx = contexte(document_type="statuts")
    rapport = agent.auditer(ctx, finaliser=False)
    a = anomalie()
    rapport.anomalies.append(a)

    def fabrique(nom):
        raise RuntimeError("config absente")

    agent.auditer_llm(ctx, rapport, fabrique)
    assert a.explication is None and rapport.statut != "en_cours"


if __name__ == "__main__":
    echecs = 0
    for nom, fonction in sorted(globals().items()):
        if not nom.startswith("test_") or not callable(fonction):
            continue
        try:
            fonction()
            print(f"  OK    {nom}")
        except Exception as exc:  # noqa: BLE001
            echecs += 1
            print(f"  ECHEC {nom}\n          {type(exc).__name__}: {exc}")
    print()
    print("  TOUT PASSE" if not echecs else f"  {echecs} ECHEC(S)")
    raise SystemExit(1 if echecs else 0)
