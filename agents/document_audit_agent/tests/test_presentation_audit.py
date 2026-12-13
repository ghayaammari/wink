"""Service 1.1.17 — phrases de présentation des anomalies (écran et PDF)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://x:x@localhost/x")
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.entrepreneur.services import document_audit_presentation_service as p  # noqa: E402


def test_une_obligation_absente_n_a_pas_le_libelle_technique():
    assert p.libelle_sans_cible("LEG") == "Mentions non retrouvées"
    assert "cible" not in p.libelle_sans_cible("LEG").lower()


def test_les_autres_familles_disent_ensemble_du_document():
    assert p.libelle_sans_cible("INT") == p.libelle_sans_cible("OBS") == "Ensemble du document"


def test_pourquoi_demande_cite_la_base_legale_connue():
    assert "C. civ. 1835" in p.pourquoi_demande("LEG", "C. civ. 1835")


def test_pas_de_base_legale_pas_de_reference_inventee():
    assert p.pourquoi_demande("LEG", None) is None
    assert p.pourquoi_demande("LEG", "") is None


def test_pourquoi_demande_seulement_pour_la_famille_leg():
    assert p.pourquoi_demande("INT", "C. civ. 1835") is None


def test_que_faire_par_controle_puis_par_famille():
    assert "à ajouter" in p.que_faire("LEG", "C-01")
    assert "harmonisez" in p.que_faire("INT", "C-11")
    assert "profil" in p.que_faire("OBS", "C-04")


def test_un_controle_int_sans_consigne_n_en_recoit_pas():
    assert p.que_faire("INT", "C-07") is None


def test_limite_vide_quand_le_controle_a_tout_couvert():
    assert p.limite_perimetre("C-03", "sans_anomalie", None, []) is None
    assert p.limite_perimetre("C-04", "avec_anomalies", None, None) is None


def test_limite_quand_le_controle_n_a_pas_tourne():
    assert "pas pu être faite" in p.limite_perimetre("C-06", "non_effectue", "Erreur interne : x", [])


def test_limite_quand_des_parties_sont_introuvables():
    assert "localisées" in p.limite_perimetre("C-05", "sans_anomalie", None, ["Article 4"])


def test_limite_connue_d_un_controle_remplace_le_detail_technique():
    texte = p.limite_perimetre("C-11", "avec_anomalies", "Document trop long pour un seul appel", [])
    assert "Document long" in texte and "seul appel" not in texte


def test_limite_generique_pour_un_detail_inconnu_jamais_de_faux_silence():
    assert p.limite_perimetre("C-99", "sans_anomalie", "quelque chose", []) == "Cette vérification n'a été menée que partiellement."


def test_reserve_pour_un_constat_du_modele_pas_pour_le_code():
    assert p.a_confirmer("llm") and p.a_confirmer("les_deux")
    assert p.a_confirmer("code") is None


def test_aucune_phrase_ne_donne_de_verdict():
    textes = [p.pourquoi_demande("LEG", "X"), p.que_faire("LEG", "C-01"), p.que_faire("OBS", "C-04"), p.a_confirmer("llm")]
    assert not any("conforme" in t.lower() for t in textes)


def _blocs():
    return [
        {"libelle": "Article 6 – Apports (page 2)", "cible": "a6", "cible_type": "article", "est_ouvrable": True},
        {"libelle": "Article 7 – Capital social (page 2)", "cible": "a7", "cible_type": "article", "est_ouvrable": True},
    ]


def test_preuves_rattache_chaque_citation_a_son_bloc():
    notes = [
        "« Il est divisé en 4 actions. » — Article 7 – Capital social (page 2)",
        "« apporte 14 000 euros pour 3 actions. » — Article 6 – Apports (page 2)",
    ]
    liste, restantes = p.preuves(_blocs(), notes)
    assert liste[0]["citation"] == "« apporte 14 000 euros pour 3 actions. »"
    assert liste[1]["citation"] == "« Il est divisé en 4 actions. »"
    assert restantes == []


def test_une_note_non_rattachee_n_est_jamais_perdue():
    liste, restantes = p.preuves(_blocs(), ["Une remarque sans suffixe"])
    assert all(b["citation"] is None for b in liste)
    assert restantes == ["Une remarque sans suffixe"]


def test_pas_de_preuves_avec_un_seul_bloc():
    assert p.preuves(_blocs()[:1], ["x"]) is None
