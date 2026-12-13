"""Progression de l'analyse (service 1.1.17) : étapes, signe de vie, pause, clôture.

Session de base SIMULÉE, comme `test_service_deux_temps.py` dont on réutilise les doublures :
on vérifie ce qui est écrit et dans quel ordre, pas SQLAlchemy.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_audit_agent.suivi import signaler
from agents.document_audit_agent.tests.test_service_deux_temps import (
    FauxDB,
    installer,
    rapport_db,
)
from backend.entrepreneur.services import document_audit_presentation_service as presentation
from backend.entrepreneur.services import document_audit_progression_service as progression
from backend.entrepreneur.services import document_audit_service as service

FINIES = ("termine", "echec")


def codes(etapes):
    return [e["code"] for e in etapes]


# ----------------------------------------------------------------- les étapes prévues


def test_statuts_a_cinq_etapes_dans_l_ordre_la_lecture_deja_en_cours():
    etapes = progression.etapes_initiales("statuts")
    assert codes(etapes) == ["lecture", "controles_rapides", "C-01", "C-11", "explications"]
    assert etapes[0]["statut"] == "en_cours" and etapes[0]["debut"]
    assert all(e["statut"] == "en_attente" for e in etapes[1:])


def test_un_document_sans_controle_llm_n_a_pas_d_etape_fantome():
    etapes = progression.etapes_initiales("pacte_fondateurs")
    assert codes(etapes) == ["lecture", "controles_rapides"]


def test_les_libelles_sont_ceux_de_l_utilisateur_pas_ceux_du_controle():
    libelles = {e["code"]: e["libelle"] for e in progression.etapes_initiales("statuts")}
    assert libelles["C-01"] == "Mentions légalement requises"
    assert libelles["C-11"] == "Contradictions entre clauses"


def test_le_resume_compte_les_etapes_finies_et_nomme_l_etape_en_cours():
    etapes = progression.etapes_initiales("statuts")
    etapes[0]["statut"] = "termine"
    etapes[1]["statut"] = "termine"
    etapes[2]["statut"] = "en_cours"
    assert progression.resume(etapes) == {
        "terminees": 2, "total": 5, "etape_en_cours": "Mentions légalement requises",
    }


def test_un_ancien_rapport_sans_etapes_n_affiche_pas_de_zero_sur_zero():
    assert progression.resume([]) == {"terminees": 0, "total": 0, "etape_en_cours": None}
    assert progression.resume(None)["total"] == 0


# ------------------------------------------------------------- le parcours complet


def test_le_parcours_ecrit_chaque_etape_au_fil_de_l_eau(monkeypatch):
    rdb = rapport_db(etapes=progression.etapes_initiales("statuts"))
    db = FauxDB(rdb)
    photos = []
    installer(monkeypatch, observateur=lambda: photos.append(copy.deepcopy(rdb.etapes)))
    service._executer(db, rdb)

    statut = lambda photo, code: next(e["statut"] for e in photo if e["code"] == code)  # noqa: E731
    premier_appel = photos[0]  # pendant C-01
    assert statut(premier_appel, "lecture") == "termine"
    assert statut(premier_appel, "controles_rapides") == "termine"
    assert statut(premier_appel, "C-01") == "en_cours"
    assert statut(premier_appel, "C-11") == "en_attente", "pas de « terminé » avant d'avoir tourné"
    assert all(e["statut"] in FINIES for e in rdb.etapes), "rien ne reste en cours à la fin"
    assert rdb.mis_a_jour_le is not None and rdb.en_pause_jusqua is None


def test_un_lot_termine_est_visible_avec_son_compteur(monkeypatch):
    """Le compteur `fait/total` de C-01 est écrit et commité après chaque lot."""
    rdb = rapport_db(etapes=progression.etapes_initiales("statuts"))
    db = FauxDB(rdb)
    installer(monkeypatch)
    vus = []
    vrai = progression.SuiviProgression.avancement

    def espion(self, code, fait, total):
        vrai(self, code, fait, total)
        vus.append((code, copy.deepcopy(next(e for e in rdb.etapes if e["code"] == code))))

    monkeypatch.setattr(progression.SuiviProgression, "avancement", espion)
    service._executer(db, rdb)
    assert vus, "C-01 signale au moins un lot"
    code, etape = vus[-1]
    assert code == "C-01" and etape["fait"] == etape["total"] >= 1


def test_les_anomalies_llm_ne_sont_jamais_ecrites_deux_fois(monkeypatch):
    rdb = rapport_db(etapes=progression.etapes_initiales("statuts"))
    db = FauxDB(rdb)
    installer(monkeypatch, couvertes=())
    service._executer(db, rdb)
    # Deux obligations absentes = deux lignes, chacune ajoutée UNE fois (jamais par le suivi
    # puis encore par la clôture). On compare des objets, pas des messages : le faux modèle
    # donne le même message aux deux.
    assert len(db.ajoutes) == 2
    assert len({id(a) for a in db.ajoutes}) == len(db.ajoutes)
    assert rdb.compteurs["total"] == len(db.ajoutes)


def test_un_document_sans_llm_termine_ses_deux_etapes(monkeypatch):
    rdb = rapport_db("pacte_fondateurs", etapes=progression.etapes_initiales("pacte_fondateurs"))
    installer(monkeypatch, document_type="pacte_fondateurs")
    service._executer(FauxDB(rdb), rdb)
    assert [e["statut"] for e in rdb.etapes] == ["termine", "termine"]


# ----------------------------------------------------------------- pause du quota


def faux_suivi(rdb=None):
    rdb = rdb or rapport_db(etapes=progression.etapes_initiales("statuts"))
    return rdb, progression.SuiviProgression(FauxDB(rdb), rdb, lambda anomalies: None)


def test_la_pause_met_l_etape_en_pause_puis_la_reprend():
    rdb, suivi = faux_suivi()
    suivi.controle_demarre("C-01")
    suivi.attente(45)
    c01 = next(e for e in rdb.etapes if e["code"] == "C-01")
    assert c01["statut"] == "en_pause" and rdb.en_pause_jusqua > datetime.now(timezone.utc)
    suivi.attente(0)
    c01 = next(e for e in rdb.etapes if e["code"] == "C-01")
    assert c01["statut"] == "en_cours" and rdb.en_pause_jusqua is None


def test_un_lot_abouti_leve_la_pause():
    rdb, suivi = faux_suivi()
    suivi.controle_demarre("C-01")
    suivi.attente(45)
    suivi.avancement("C-01", 2, 5)
    assert rdb.en_pause_jusqua is None


def test_message_de_pause_en_mots_simples_et_seulement_pendant_l_analyse():
    maintenant = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    dans = lambda s: maintenant + timedelta(seconds=s)  # noqa: E731
    assert "environ 1 minute" in presentation.message_pause(dans(40), maintenant, "en_cours")
    assert "environ 3 minutes" in presentation.message_pause(dans(150), maintenant, "en_cours")
    assert presentation.message_pause(None, maintenant, "en_cours") is None
    assert presentation.message_pause(dans(-5), maintenant, "en_cours") is None
    assert presentation.message_pause(dans(40), maintenant, "termine") is None, "pause périmée sur rapport clos"


# ------------------------------------------------------------ signe de vie, clôture


def test_un_rapport_qui_donne_signe_de_vie_n_est_pas_expire_meme_s_il_est_ancien():
    maintenant = datetime.now(timezone.utc)
    rdb = rapport_db(analyse_le=maintenant - timedelta(hours=1), mis_a_jour_le=maintenant - timedelta(minutes=1),
                     perimetre=[{"code_controle": "C-02"}], etapes=progression.etapes_initiales("statuts"))
    service._expirer_si_bloque(FauxDB(rdb), rdb)
    assert rdb.statut == "en_cours"


def test_un_rapport_sans_nouvelle_depuis_le_delai_devient_partiel_et_ferme_ses_etapes():
    maintenant = datetime.now(timezone.utc)
    rdb = rapport_db(mis_a_jour_le=maintenant - service.DELAI_SANS_SIGNE_DE_VIE - timedelta(minutes=1),
                     perimetre=[{"code_controle": "C-02", "libelle": "x", "statut": "sans_anomalie"}],
                     etapes=progression.etapes_initiales("statuts"))
    service._expirer_si_bloque(FauxDB(rdb), rdb)
    assert rdb.statut == "partiel"
    assert all(e["statut"] in FINIES for e in rdb.etapes)


def test_une_pause_annoncee_repousse_l_echeance():
    maintenant = datetime.now(timezone.utc)
    rdb = rapport_db(mis_a_jour_le=maintenant - timedelta(minutes=8), en_pause_jusqua=maintenant + timedelta(minutes=1),
                     perimetre=[{"code_controle": "C-02"}])
    service._expirer_si_bloque(FauxDB(rdb), rdb)
    assert rdb.statut == "en_cours"


def test_un_ancien_rapport_sans_signe_de_vie_garde_le_delai_global():
    rdb = rapport_db(analyse_le=datetime.now(timezone.utc) - service.DELAI_MAX_EN_COURS - timedelta(minutes=1),
                     perimetre=[])
    service._expirer_si_bloque(FauxDB(rdb), rdb)
    assert rdb.statut == "echec"


def test_une_erreur_ferme_les_etapes_non_finies():
    rdb = rapport_db(perimetre=[], etapes=progression.etapes_initiales("statuts"))
    service._marquer_echec(FauxDB(rdb), "a1")
    assert rdb.statut == "echec"
    assert all(e["statut"] == "echec" and e["fin"] for e in rdb.etapes)
    assert rdb.en_pause_jusqua is None


def test_un_document_non_analysable_ferme_la_lecture(monkeypatch):
    rdb = rapport_db(etapes=progression.etapes_initiales("statuts"))
    installer(monkeypatch)
    monkeypatch.setattr(service, "charger_instance",
                        lambda db, vid: SimpleNamespace(analysable=False, bloquant="PDF illisible"))
    service._executer(FauxDB(rdb), rdb)
    assert rdb.statut == "echec" and all(e["statut"] == "echec" for e in rdb.etapes)


# ----------------------------------------------- la progression ne casse jamais l'analyse


class DBQuiRefuse(FauxDB):
    def __init__(self, rdb):
        super().__init__(rdb)
        self.retours = 0

    def commit(self):
        raise RuntimeError("base indisponible")

    def rollback(self):
        self.retours += 1


def test_un_commit_qui_echoue_est_journalise_et_n_interrompt_pas():
    rdb = rapport_db(etapes=progression.etapes_initiales("statuts"))
    db = DBQuiRefuse(rdb)
    suivi = progression.SuiviProgression(db, rdb, lambda anomalies: None)
    suivi.controle_demarre("C-01")  # ne lève pas
    assert db.retours == 1


def test_des_anomalies_dont_le_commit_a_echoue_restent_a_ecrire_a_la_fin():
    rdb = rapport_db(etapes=progression.etapes_initiales("statuts"))
    suivi = progression.SuiviProgression(DBQuiRefuse(rdb), rdb, lambda anomalies: None)
    anomalie = object()
    rapport = SimpleNamespace(
        perimetre=[SimpleNamespace(statut="avec_anomalies", to_dict=lambda: {"code_controle": "C-01"})],
        compteurs=lambda: {"total": 1},
    )
    suivi.controle_termine("C-01", rapport, [anomalie])
    assert not suivi.deja_ecrite(anomalie), "rollback : l'anomalie n'est pas en base"


def test_un_suivi_defaillant_n_arrete_pas_l_agent():
    class Casse:
        def controle_demarre(self, code):
            raise RuntimeError("boum")

    signaler(Casse(), "controle_demarre", "C-01")  # ne lève pas
    signaler(None, "controle_demarre", "C-01")      # pas de suivi : rien


def test_un_rappel_d_avancement_defaillant_n_arrete_pas_un_controle():
    contexte = ContexteAudit.__new__(ContexteAudit)
    contexte.signaler_avancement = lambda fait, total: 1 / 0
    contexte.avancer(1, 3)  # ne lève pas
