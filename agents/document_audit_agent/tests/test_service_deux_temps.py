"""Service d'audit : exécution en deux temps, clôture d'un job bloqué, échec partiel.

Session de base SIMULÉE (aucune base réelle) : on vérifie l'ordre des écritures et
les statuts, pas SQLAlchemy. L'aller-retour avec la vraie base est dans
`test_persistance.py`, lancé par l'utilisateur.

(L'architecture du projet ne prévoit pas de dossier de tests côté backend ;
ces tests vivent donc avec ceux de l'agent, comme `test_persistance.py`.)
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit  # noqa: E402
from agents.document_audit_agent.llm_commun import CacheMemoire  # noqa: E402
from backend.entrepreneur.models.document_version import DocumentVersion  # noqa: E402
from backend.entrepreneur.services import document_audit_service as service  # noqa: E402

OBLIGATIONS = [
    {"obligation": "La dénomination sociale", "base_legale": "C. com. L210-2"},
    {"obligation": "Les modalités de nomination du président", "base_legale": "C. com. L227-6"},
]


class FauxQuery:
    def __init__(self, objet):
        self.objet = objet

    def filter(self, *_a, **_k):
        return self

    def first(self):
        return self.objet


class FauxDB:
    def __init__(self, rapport_db):
        self.rapport_db = rapport_db
        self.version = SimpleNamespace(id="v1")
        self.ajoutes = []
        self.journal = []  # (statut, nb anomalies ajoutées, codes de périmètre) à chaque commit

    def query(self, modele):
        return FauxQuery(self.version if modele is DocumentVersion else self.rapport_db)

    def add(self, objet):
        self.ajoutes.append(objet)

    def flush(self):
        pass

    def commit(self):
        self.journal.append((
            self.rapport_db.statut,
            len(self.ajoutes),
            [p["code_controle"] for p in (self.rapport_db.perimetre or [])],
        ))


def rapport_db(document_type="statuts", **kw):
    base = dict(id="a1", document_version_id="v1", document_type=document_type, statut="en_cours",
                perimetre=[], compteurs={}, analyse_le=datetime.now(timezone.utc), duree_ms=None,
                message_statut=None, etapes=[], mis_a_jour_le=None, en_pause_jusqua=None)
    base.update(kw)
    return SimpleNamespace(**base)


def contexte(document_type="statuts"):
    bloc = BlocAudite(ordre=1, libelle="a", type_bloc="article", titre="Article 1",
                      texte="La société est dénommée Wink.", page_debut=1, code_section="s1",
                      code_clause=None, article_reference=None, numero_affiche=None)
    return ContexteAudit(document_version_id="v1", document_type=document_type, version_number=1,
                         instance=SimpleNamespace(), blocs=[bloc], obligations=OBLIGATIONS)


def installer(monkeypatch, document_type="statuts", couvertes=(0,), observateur=None):
    """Branche le service sur un contexte fabriqué et un faux LLM. `observateur()`
    est appelé à chaque appel du modèle (pour photographier l'état de la base)."""
    appels = []

    def faux(systeme, utilisateur):
        if observateur:
            observateur()
        donnees = json.loads(utilisateur)
        appels.append(donnees)
        if "articles" in donnees:
            return json.dumps({"obligations": [{"id": i, "couverte": True, "code_section": "s1",
                                                 "citation": "La société est dénommée Wink."}
                                                for i in couvertes]})
        return json.dumps({"jugements": [
            {"id": o["id"], "message_court": "Mention absente", "message": "Non traitée dans le texte.",
             "gravite": "important", "confiance": "moyenne", "incertitude": "peut figurer ailleurs"}
            for o in donnees["obligations_manquantes"]]})

    fabriques = []

    def fabrique(nom, **_kw):
        fabriques.append(nom)
        return faux

    monkeypatch.setattr(service, "charger_instance", lambda db, vid: SimpleNamespace(analysable=True))
    monkeypatch.setattr(service, "charger_contexte", lambda db, instance: contexte(document_type))
    monkeypatch.setattr(service, "fabriquer_appel_llm", fabrique)
    monkeypatch.setattr(service, "CacheJugementsDB", lambda db: CacheMemoire())
    return appels, fabriques


def test_les_resultats_rapides_sont_enregistres_avant_le_premier_appel_au_modele(monkeypatch):
    rdb = rapport_db()
    db = FauxDB(rdb)
    photo = []
    installer(monkeypatch, observateur=lambda: photo.append(list(db.journal)))
    service._executer(db, rdb)

    avant_premier_appel = photo[0]
    assert avant_premier_appel, "le 1er temps doit être commité avant d'appeler le modèle"
    statut, _nb, codes = avant_premier_appel[-1]
    assert statut == "en_cours", "pas de « terminé » tant que C-01 n'a pas tourné"
    assert codes and "C-01" not in codes, "contrôles rapides visibles, C-01 pas encore"


def test_le_second_temps_cloture_la_meme_ligne_et_n_ajoute_que_les_anomalies_llm(monkeypatch):
    rdb = rapport_db()
    db = FauxDB(rdb)
    installer(monkeypatch, couvertes=(0,))
    service._executer(db, rdb)

    assert rdb.statut in ("termine", "partiel") and rdb.statut != "en_cours"
    assert "C-01" in [p["code_controle"] for p in rdb.perimetre]
    ajoutes_llm = [a for a in db.ajoutes if a.code_controle == "C-01"]
    assert len(ajoutes_llm) == 1 and ajoutes_llm[0].famille == "LEG"
    assert ajoutes_llm[0].confiance != "haute"
    assert rdb.compteurs["total"] == len(db.ajoutes), "compteurs recalculés depuis toutes les anomalies"
    cles = [(a.code, a.message) for a in db.ajoutes]
    assert len(cles) == len(set(cles)), "aucune anomalie écrite deux fois"


def test_l_explication_4b_est_ajoutee_sur_la_ligne_rapide_deja_ecrite(monkeypatch):
    """4.B : l'anomalie rapide est en base depuis le 1er temps ; son explication, produite
    au 2e temps, va sur LA MEME ligne (aucune ligne en double), `message` intact."""
    from agents.document_audit_agent.anomalie import Anomalie

    rdb = rapport_db()
    db = FauxDB(rdb)
    installer(monkeypatch, couvertes=(0,))
    fabrique_c01 = service.fabriquer_appel_llm

    def fabrique(nom, **_kw):
        c01 = fabrique_c01(nom)

        def appel(systeme, utilisateur):
            donnees = json.loads(utilisateur)
            if "problemes" in donnees:
                return json.dumps({"explications": [
                    {"code": p["code"], "explication": "Le capital doit être renseigné pour que le texte ait un sens."}
                    for p in donnees["problemes"]]})
            return c01(systeme, utilisateur)

        return appel

    monkeypatch.setattr(service, "fabriquer_appel_llm", fabrique)
    vrai = service.auditer
    rapide = Anomalie(code="capital_non_renseigne", message_court="Capital non renseigné",
                      message="Le capital n'a pas été renseigné.", gravite="important",
                      famille="INT", code_controle="C-03", cible_libelle="Article 6")

    def auditer_avec_anomalie(ctx, finaliser=True):
        rapport = vrai(ctx, finaliser=finaliser)
        rapport.anomalies.append(rapide)
        return rapport

    monkeypatch.setattr(service, "auditer", auditer_avec_anomalie)
    service._executer(db, rdb)

    lignes = [a for a in db.ajoutes if a.code == "capital_non_renseigne"]
    assert len(lignes) == 1, "une seule ligne : l'explication met à jour, elle n'ajoute pas"
    assert lignes[0].explication and "capital" in lignes[0].explication
    assert lignes[0].message == "Le capital n'a pas été renseigné." and lignes[0].source == "code"


def test_le_pacte_se_fait_en_un_seul_temps_sans_appeler_le_modele(monkeypatch):
    rdb = rapport_db("pacte_fondateurs")
    db = FauxDB(rdb)
    appels, fabriques = installer(monkeypatch, document_type="pacte_fondateurs")
    service._executer(db, rdb)
    assert fabriques == [] and appels == []
    assert rdb.statut in ("termine", "partiel")
    assert "C-01" not in [p["code_controle"] for p in rdb.perimetre]


def test_un_modele_indisponible_laisse_les_resultats_rapides_et_declare_c01_non_effectue(monkeypatch):
    rdb = rapport_db()
    db = FauxDB(rdb)
    installer(monkeypatch)

    def casse(nom, **_kw):
        raise RuntimeError("GROQ_API_KEY manquant")

    monkeypatch.setattr(service, "fabriquer_appel_llm", casse)
    service._executer(db, rdb)
    c01 = next(p for p in rdb.perimetre if p["code_controle"] == "C-01")
    assert c01["statut"] == "non_effectue" and c01["detail"]
    assert rdb.statut == "partiel" and rdb.message_statut
    assert "GROQ_API_KEY" not in (rdb.message_statut or "") + c01["detail"]


# ------------------------------------------------------- job bloqué / échec partiel


def vieux(**kw):
    return rapport_db(analyse_le=datetime.now(timezone.utc) - service.DELAI_MAX_EN_COURS - timedelta(minutes=1), **kw)


def test_un_rapport_en_cours_trop_ancien_avec_resultats_rapides_devient_partiel():
    rdb = vieux(perimetre=[{"code_controle": "C-02", "libelle": "x", "statut": "sans_anomalie"}])
    db = FauxDB(rdb)
    service._expirer_si_bloque(db, rdb)
    assert rdb.statut == "partiel"
    c01 = next(p for p in rdb.perimetre if p["code_controle"] == "C-01")
    assert c01["statut"] == "non_effectue" and "interrompue" in c01["detail"]
    assert any(p["code_controle"] == "C-02" for p in rdb.perimetre), "résultats rapides conservés"


def test_un_rapport_en_cours_trop_ancien_sans_rien_devient_echec():
    rdb = vieux(perimetre=[])
    service._expirer_si_bloque(FauxDB(rdb), rdb)
    assert rdb.statut == "echec" and "pas analysé" in rdb.message_statut


def test_un_rapport_recent_ou_deja_clos_n_est_pas_touche():
    recent = rapport_db(perimetre=[{"code_controle": "C-02"}])
    service._expirer_si_bloque(FauxDB(recent), recent)
    assert recent.statut == "en_cours"
    clos = vieux(statut="termine", perimetre=[{"code_controle": "C-02"}])
    service._expirer_si_bloque(FauxDB(clos), clos)
    assert clos.statut == "termine"
    service._expirer_si_bloque(FauxDB(None), None)  # pas de rapport : rien


def test_une_erreur_au_second_temps_ne_detruit_pas_les_resultats_rapides():
    rdb = rapport_db(perimetre=[{"code_controle": "C-02", "libelle": "x", "statut": "sans_anomalie"}])
    service._marquer_echec(FauxDB(rdb), "a1")
    assert rdb.statut == "partiel", "le 1er temps reste exact : pas « echec »"
    assert any(p["code_controle"] == "C-01" and p["statut"] == "non_effectue" for p in rdb.perimetre)


def test_une_erreur_avant_tout_resultat_reste_un_echec():
    rdb = rapport_db(perimetre=[])
    service._marquer_echec(FauxDB(rdb), "a1")
    assert rdb.statut == "echec"
