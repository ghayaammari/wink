"""Tests du contrat de données de l'audit. Aucun acces base.

Lancer : python agents/document_audit_agent/tests/test_contrat.py

Ces tests ne verifient pas que le code "marche" -- ils verifient qu'il
respecte les regles de fond. Une anomalie invalide doit etre refusee ici, avant
la base : une ligne douteuse stockee est une ligne qui sera affichee a
l'utilisateur.

La regle la plus importante est `test_aucune_anomalie_ne_conclut` : aucun
`message` ne doit contenir un mot de verdict. Un verdict que l'utilisateur ne
peut pas verifier le pousse a cesser de chercher, et c'est le risque dominant de
l'exercice.
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent.anomalie import (  # noqa: E402
    FAMILLES,
    FAMILLE_INT,
    FAMILLE_OBS,
    CONFIANCE_HAUTE,
    CONFIANCE_MOYENNE,
    CIBLE_ARTICLE,
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    GRAVITE_MINEUR,
    MOTS_DE_VERDICT,
    SOURCE_CODE,
    SOURCE_LLM,
    STATUT_OUVERT,
    Anomalie,
    depuis_probleme,
)
from agents.document_audit_agent.rapport import (  # noqa: E402
    PERIMETRE_AVEC_ANOMALIES,
    PERIMETRE_NON_EFFECTUE,
    PERIMETRE_SANS_ANOMALIE,
    RAPPORT_PARTIEL,
    RAPPORT_TERMINE,
    Perimetre,
    RapportAudit,
)
from agents.document_generation_validation.probleme import Probleme  # noqa: E402


def valide(**kwargs) -> Anomalie:
    defauts = dict(
        code="capital_divergent",
        message_court="Capital different du profil",
        message="Le document indique 20 000 €, le profil indique 25 000 €.",
        gravite=GRAVITE_IMPORTANT,
        cible_type=CIBLE_ARTICLE,
        cible="titre_article_7",
        code_controle="C-03",
        famille=FAMILLE_OBS,
        source=SOURCE_CODE,
        confiance=CONFIANCE_HAUTE,
    )
    defauts.update(kwargs)
    return Anomalie(**defauts)


# ---------------------------------------------------------- l'anomalie valide

def test_une_anomalie_bien_formee_ne_declenche_rien():
    assert valide().incoherences() == []


def test_les_champs_visibles_par_defaut_ont_une_valeur():
    a = valide()
    assert a.statut == STATUT_OUVERT
    assert a.source == SOURCE_CODE
    assert a.code_controle
    assert a.est_ouvrable


# ------------------------------------------------------ regle 1 : pas de verdict

def test_une_affirmation_globale_est_refusee():
    """Aucun message ne peut affirmer quoi QUE CE SOIT du document entier.
    C'est la regle la plus structurante du chantier : un verdict que
    l'utilisateur ne peut pas verifier l'amene a arreter de chercher, et c'est
    le risque dominant de l'exercice."""
    for verdict in (
        "Votre document est complet.",
        "Votre document est conforme au Code de commerce.",
        "Le document est valide pour un depot au greffe.",
        "Vos statuts sont conformes.",
        "Aucun probleme detecte.",
        "Aucune anomalie sur ce document.",
        "Rien a signaler, votre pacte est complet.",
    ):
        manquements = valide(message=verdict).incoherences()
        assert any("verdict global" in m for m in manquements), verdict


def test_un_constat_local_qui_contient_un_mot_de_verdict_est_accepte():
    """« La liste des associes n'est pas complete » est un constat EXACT.
    Une detection par mot isole produirait des faux positifs -- et un rapport
    qui refuse ses propres constats deviendrait muet."""
    constats = (
        "La liste des associes n'est pas complete : 2 associes sans adresse.",
        "Les mentions exigees par le greffe ne sont pas toutes presentes.",
        "Aucune clause ne traite le sort des actions en cas de deces.",
        "Le chapitre sur la transmission n'a aucune clause.",
    )
    for constat in constats:
        assert valide(message=constat).incoherences() == [], constat


def test_la_detection_de_verdit_ne_depend_pas_du_paquet_de_caracteres():
    """Les accents et la casse ne doivent pas faire echapper un verdict."""
    for variante in (
        "Votre document est conforme.",
        "VOTRE DOCUMENT EST COMPLET.",
        "votre document est valide",
    ):
        assert valide(message=variante).a_un_verdict() is not None, variante


def test_les_constantes_de_verdict_restent_le_vocabulaire_de_reference():
    """La liste brute n'est PAS appliquee globalement : elle sert au controle
    C-01, seul controle qui parle du document entier, donc seul cas ou la regle
    brute s'applique sans faux positif."""
    assert set(MOTS_DE_VERDICT) == {"complet", "conforme", "valide", "correct"}


# ------------------------------------------------ regle 2 : source et confiance

def test_une_source_llm_ne_peut_pas_etre_haute_confiance():
    """Un LLM ne rend pas une garantie. `haute` sur une source LLM est le
    symptome d'un prompt qui croit trop a sa propre sortie."""
    a = valide(source=SOURCE_LLM, confiance=CONFIANCE_HAUTE, incertitude="jugement automatique")
    manquements = a.incoherences()
    assert any("confiance 'haute' sur une source LLM" in m for m in manquements), manquements


def test_une_source_llm_sans_incertitude_est_refusee():
    a = valide(source=SOURCE_LLM, confiance=CONFIANCE_MOYENNE, incertitude=None)
    assert any("sans incertitude" in m for m in a.incoherences())


def test_une_source_code_peut_etre_haute_confiance_sans_incertitude():
    """Le symetrique : un controle deterministe n'a pas besoin de se justifier."""
    assert valide(source=SOURCE_CODE, confiance=CONFIANCE_HAUTE, incertitude=None).incoherences() == []


# ---------------------------------------- regle 3 : jamais d'application auto

def test_valeur_a_appliquer_refusee_si_ce_nest_pas_du_code():
    valeur = {"code_section": "capital_actions_ordinaires", "variable": "montant", "valeur": "20000.00"}
    a = valide(source=SOURCE_LLM, confiance=CONFIANCE_MOYENNE, incertitude="x",
               valeur_a_appliquer=valeur)
    assert any("n'applique pas" in m for m in a.incoherences())


def test_valeur_a_appliquer_acceptee_en_source_code():
    valeur = {"code_section": "capital_actions_ordinaires", "variable": "montant", "valeur": "20000.00"}
    assert valide(source=SOURCE_CODE, valeur_a_appliquer=valeur).incoherences() == []


# ------------------------------------------------------------- tracabilite

def test_une_anomalie_sans_code_controle_est_refusee():
    """Sans `code_controle`, impossible de mesurer la derive d'un controle
    dans le temps -- et le chantier n'a pas de juriste pour le rattraper."""
    assert any("code_controle" in m for m in valide(code_controle="").incoherences())


def test_message_court_trop_long_refuse():
    long = " ".join(["un"] * 9)
    assert any("trop long" in m for m in valide(message_court=long).incoherences())
    assert valide(message_court=" ".join(["un"] * 8)).incoherences() == []


def test_valeurs_hors_nomenclature_refusees():
    for champ, valeur in [
        ("gravite", "critique"),
        ("source", "humain"),
        ("statut", "resolu"),
        ("cible_type", "paragraphe"),
        ("qui_intervient", "avocat-fiscaliste"),
        ("confiance", "certaine"),
    ]:
        manquements = valide(**{champ: valeur}).incoherences()
        assert any(f"{champ} inconnu" in m for m in manquements), (champ, manquements)


# ------------------------------------------------- conversion depuis Probleme

def test_depuis_probleme_garde_les_cinq_champs_et_remonte_la_gravite():
    probleme = Probleme(
        code="somme_depot_divergente",
        message_court="Somme deposee divergente",
        message="La somme deposee ne correspond pas au total libere.",
        gravite="bloquant",
        cible_type="section",
        cible="apports_numeraire_liberation",
        cible_libelle="Article 6 - Apports",
        base_legale="C. com. L225-7 al. 3",
        valeur_actuelle="12000",
    )
    a = depuis_probleme(probleme, "C-07", cible_type="article", famille=FAMILLE_INT)
    assert a.code == probleme.code
    assert a.message_court == probleme.message_court
    assert a.message == probleme.message
    assert a.gravite == GRAVITE_BLOQUANT
    assert a.cible_libelle == probleme.cible_libelle
    assert a.cible == probleme.cible
    assert a.base_legale == probleme.base_legale
    assert a.cible_type == "article"          # l'appelant tranche
    assert a.code_controle == "C-07"
    assert a.incoherences() == []


def test_depuis_probleme_remonte_un_avertissement_en_important():
    """Un `avertissement` de la validation preventive signifiait « tu peux
    continuer malgre tout ». En audit c'est un risque reel -> `important`.
    On ne descend jamais a `mineur` par defaut : `mineur` doit etre choisi."""
    probleme = Probleme(
        code="x", message_court="x", message="x", gravite="avertissement",
    )
    assert depuis_probleme(probleme, "C-07", famille=FAMILLE_INT).gravite == GRAVITE_IMPORTANT


def test_depuis_probleme_abandonne_valeur_a_appliquer():
    """`valeur_a_appliquer` du Probleme ne vaut que pour une session de
    redaction. L'appliquer a un document genere est impossible -- et l'audit ne
    modifie jamais un document genere."""
    probleme = Probleme(
        code="x", message_court="x", message="x",
        valeur_a_appliquer={"variable": "montant", "valeur": "20000"},
    )
    assert depuis_probleme(probleme, "C-07", famille=FAMILLE_INT).valeur_a_appliquer is None


# ---------------------------------------------------------------- le rapport

def test_le_rapport_na_pas_de_verdict():
    """Un rapport ne porte ni `verdict` ni `score`. Ce n'est pas une
    preference : un verdict non verifiable est le faux silence."""
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    champs = set(rapport.to_dict())
    assert "verdict" not in champs
    assert "score" not in champs
    assert "priorites" not in champs
    assert "perimetre" in champs


def test_les_compteurs_sont_calcules_pas_saisis():
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.anomalies = [
        valide(code="a", gravite=GRAVITE_BLOQUANT),
        valide(code="b", gravite=GRAVITE_IMPORTANT),
        valide(code="c", gravite=GRAVITE_MINEUR),
        valide(code="d", gravite=GRAVITE_IMPORTANT),
    ]
    assert rapport.compteurs() == {
        "bloquant": 1, "important": 2, "mineur": 1, "total": 4,
    }


def test_un_controle_non_effectue_passe_le_rapport_en_partiel():
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.perimetre = [
        Perimetre(code_controle="C-03", libelle="Capital", statut=PERIMETRE_SANS_ANOMALIE),
        Perimetre(code_controle="C-11", libelle="Contradictions", statut=PERIMETRE_NON_EFFECTUE,
                  detail="quota LLM epuise"),
    ]
    rapport.finaliser()
    assert rapport.statut == RAPPORT_PARTIEL
    assert [p.code_controle for p in rapport.controles_non_effectues] == ["C-11"]


def test_un_Controle_non_effectue_sans_detail_est_refuse():
    """L'utilisateur doit pouvoir comprendre pourquoi quelque chose n'a pas ete
    verifie. Une absence non expliquee est un silence."""
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.perimetre = [Perimetre(code_controle="C-11", libelle="x", statut=PERIMETRE_NON_EFFECTUE)]
    rapport.finaliser()
    assert any("sans detail" in m for m in rapport.incoherences())


def test_un_rapport_sans_perimetre_est_refuse():
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.finaliser()
    assert any("perimetre vide" in m for m in rapport.incoherences())


def test_un_statut_pose_a_la_main_contre_le_perimetre_est_refuse():
    """`finaliser()` corrige un statut pose a la main, mais un appelant qui
    ecrit directement `statut` sans passer par lui ne doit pas produire un
    rapport qui se dit complet alors qu'un controle a echoue."""
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.perimetre = [Perimetre(code_controle="C-11", libelle="x",
                                   statut=PERIMETRE_NON_EFFECTUE, detail="panne")]
    rapport.statut = RAPPORT_TERMINE          # pose a la main, finaliser() non appele
    assert any("'termine' alors qu'un controle" in m for m in rapport.incoherences())


def test_finaliser_corrige_un_statut_pose_a_la_main():
    """Le cas nominal : `finaliser()` est le seul point de sortie, il aligne
    le statut sur le perimetre."""
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.perimetre = [Perimetre(code_controle="C-11", libelle="x",
                                   statut=PERIMETRE_NON_EFFECTUE, detail="panne")]
    rapport.statut = RAPPORT_TERMINE
    rapport.finaliser()
    assert rapport.statut == RAPPORT_PARTIEL
    assert rapport.incoherences() == []


def test_les_incoherences_d_anomalie_remontent_dans_le_rapport():
    rapport = RapportAudit(document_version_id="v1", document_type="statuts")
    rapport.perimetre = [Perimetre(code_controle="C-03", libelle="x", statut=PERIMETRE_AVEC_ANOMALIES)]
    rapport.anomalies = [valide(source=SOURCE_LLM, confiance=CONFIANCE_HAUTE, incertitude="x")]
    rapport.finaliser()
    assert any("[capital_divergent]" in m for m in rapport.incoherences())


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


# ------------------------------------------------------------------ la famille

def test_famille_est_obligatoire_a_la_construction():
    """Pas de valeur par defaut : un defaut rangerait en silence toute anomalie
    oubliee dans la meme famille, et le perimetre mentirait."""
    import pytest

    with pytest.raises(TypeError):
        Anomalie(code="x", message_court="court", message="m", code_controle="C-02")


def test_une_famille_inconnue_est_un_manquement():
    manquements = valide(famille="XYZ").incoherences()
    assert any("famille inconnue" in m for m in manquements), manquements


def test_les_trois_familles_sont_acceptees():
    for famille in FAMILLES:
        assert valide(famille=famille).incoherences() == [], famille


def test_famille_est_dans_to_dict():
    assert valide().to_dict()["famille"] == FAMILLE_OBS


def test_aucun_tool_ne_construit_une_anomalie_sans_famille():
    """Garde statique : le TypeError ci-dessus ne se declenche qu'a l'execution
    d'une branche. Ici on verifie TOUS les appels `Anomalie(...)` des tools,
    y compris ceux d'une branche que les tests n'atteignent pas."""
    import ast

    dossier = Path(__file__).resolve().parent.parent / "tools"
    sans_famille = []
    for fichier in sorted(dossier.glob("*.py")):
        arbre = ast.parse(fichier.read_text(encoding="utf-8-sig"))
        for noeud in ast.walk(arbre):
            if (
                isinstance(noeud, ast.Call)
                and getattr(noeud.func, "id", None) == "Anomalie"
                and "famille" not in {k.arg for k in noeud.keywords}
            ):
                sans_famille.append(f"{fichier.name}:{noeud.lineno}")
    assert not sans_famille, sans_famille
