"""Localisation d'un passage cité : phrase complète, page, titre imprimé avec son article."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from agents.document_audit_agent import localisation as loc  # noqa: E402
from agents.document_audit_agent.llm_commun import compacter  # noqa: E402


def b(ordre, titre, type_bloc="article", texte="", page=0):
    return SimpleNamespace(ordre=ordre, titre=titre, libelle=titre, type_bloc=type_bloc,
                           texte=texte, page_debut=page)


# ------------------------------------------------------------------ texte compacté


@pytest.mark.parametrize("texte", [
    "La durée de la société est de 99 ans.",
    "Sous réservedes dispositions « légales », l'Œuvre — n° 12 !",
    "Été à Genève, déjà\nretour : 10 €",
    "",
])
def test_la_forme_compactee_avec_positions_est_celle_de_compacter(texte):
    compact, positions = loc._compacter_avec_positions(texte)
    assert compact == compacter(texte)
    assert len(positions) == len(compact)
    assert all(texte[p].isalnum() for p in positions)


# ---------------------------------------------------------------- phrase complète

TEXTE = ("Capital\nLe capital est fixé à 1 000 euros. La durée de la société est de 99 ans "
         "à compter de son immatriculation. Le siège est à Paris.")


def test_un_fragment_est_elargi_a_la_phrase_entiere():
    assert loc.phrase_complete(TEXTE, "est de 99 ans") == (
        "La durée de la société est de 99 ans à compter de son immatriculation.")


def test_le_titre_du_bloc_n_est_pas_une_phrase_du_corps():
    texte = "Article 3 – Durée\nLa durée de la société est de 99 ans."
    assert loc.phrase_complete(texte, "est de 99 ans", titre="Article 3 – Durée") == \
        "La durée de la société est de 99 ans."


def test_une_citation_qui_empiete_sur_le_titre_n_est_pas_elargie():
    texte = "Article 3 – Durée\nLa durée de la société est de 99 ans."
    assert loc.phrase_complete(texte, "Article 3 – Durée La durée de la société", titre="Article 3 – Durée") is None


def test_une_abreviation_ne_coupe_pas_la_phrase():
    texte = ("Conformément à l'art. 1189 du Code civil, les clauses s'interprètent les unes "
             "par rapport aux autres. Autre phrase.")
    assert loc.phrase_complete(texte, "les clauses s'interprètent") == (
        "Conformément à l'art. 1189 du Code civil, les clauses s'interprètent les unes par "
        "rapport aux autres.")


def test_un_nombre_a_virgule_ou_a_point_ne_coupe_pas_la_phrase():
    texte = "Le capital est de 10.000 euros divisé en 100 actions. Suite."
    assert loc.phrase_complete(texte, "divisé en 100 actions") == \
        "Le capital est de 10.000 euros divisé en 100 actions."


def test_une_initiale_ne_coupe_pas_la_phrase():
    texte = "Le président est M. Jean Dupont, associé fondateur. Fin."
    assert loc.phrase_complete(texte, "associé fondateur") == \
        "Le président est M. Jean Dupont, associé fondateur."


def test_les_retours_a_la_ligne_du_pdf_sont_remplaces_par_des_espaces():
    texte = "La durée de la société\nest de 99 ans\nà compter de son immatriculation. Suite."
    assert loc.phrase_complete(texte, "est de 99 ans") == \
        "La durée de la société est de 99 ans à compter de son immatriculation."


def test_une_citation_a_cheval_sur_deux_phrases_donne_les_deux():
    texte = "Première phrase du texte. Seconde phrase du texte. Troisième."
    assert loc.phrase_complete(texte, "du texte. Seconde phrase") == \
        "Première phrase du texte. Seconde phrase du texte."


def test_une_phrase_sans_point_final_va_jusqu_a_la_fin_du_bloc():
    assert loc.phrase_complete("Début. La durée est de 99 ans", "est de 99 ans") == "La durée est de 99 ans"


def test_les_mots_colles_par_l_extraction_pdf_sont_retrouves():
    texte = "Sous réservedes dispositions légales, la société dure 99 ans. Suite."
    assert loc.phrase_complete(texte, "réserve des dispositions légales") == \
        "Sous réservedes dispositions légales, la société dure 99 ans."


def test_citation_absente_ou_vide_rend_none():
    assert loc.phrase_complete(TEXTE, "une phrase qui n'existe pas du tout") is None
    assert loc.phrase_complete(TEXTE, "") is None


def test_un_resultat_trop_long_rend_none(monkeypatch):
    monkeypatch.setattr(loc, "MAX_CARACTERES_PHRASE", 20)
    assert loc.phrase_complete(TEXTE, "est de 99 ans") is None


# Cas MESURÉS sur les statuts réels du coffre-fort (voir structure-coffre-fort-sortie.md).

RECAP = ("Récapitulation des apports formant le capital social L'ensemble des apports effectués à la "
         "Société qui forment le capital social s'élève à la somme de (capital social non renseigné) "
         "euros représentant : 1o Les apports en numéraire pour un montant total de : 0 euros "
         "2o Les apports en nature évalués pour un montant total de : 0 euros "
         "Total égal au montant du capital social (capital social non renseigné) euros")


def test_un_point_d_enumeration_sans_point_final_est_une_phrase_a_part():
    phrase = loc.phrase_complete(
        RECAP, "Les apports en numéraire pour un montant total de : 0 euros",
        titre="6.3 Récapitulation des apports formant le capital social")
    assert phrase == "1o Les apports en numéraire pour un montant total de : 0 euros"


def test_le_titre_est_retire_meme_quand_le_texte_commence_sans_son_numero():
    phrase = loc.phrase_complete(
        RECAP, "L'ensemble des apports effectués à la Société",
        titre="6.3 Récapitulation des apports formant le capital social")
    assert phrase.startswith("L'ensemble des apports") and "Récapitulation" not in phrase


def test_une_note_du_gabarit_avant_le_titre_n_entre_pas_dans_la_phrase():
    texte = ("bloc répété pour chaque associé : le patron ci-après) 6.1 Apports en numéraire "
             "Jean apporte à la Société une somme totale de 10 euros, entièrement libérées. Suite.")
    assert loc.phrase_complete(
        texte, "apporte à la Société une somme totale de 10 euros", titre="6.1 Apports en numéraire"
    ) == "Jean apporte à la Société une somme totale de 10 euros, entièrement libérées."


def test_un_titre_court_n_est_pas_cherche_au_milieu_du_texte():
    """« Durée » est aussi un mot du corps : le couper là amputerait la phrase."""
    texte = "La durée de la société est de 99 ans."
    assert loc.phrase_complete(texte, "est de 99 ans", titre="Durée") == texte


def test_un_titre_court_en_tete_du_texte_est_retire():
    texte = "Durée La durée de la société est de 99 ans."
    assert loc.phrase_complete(texte, "est de 99 ans", titre="Durée") == "La durée de la société est de 99 ans."


def test_les_points_a_b_c_d_une_enumeration_sont_des_phrases_separees():
    texte = "Le président peut : a) Céder les actions de la société ; b) Convoquer les associés ; c) Rien d'autre."
    assert loc.phrase_complete(texte, "Convoquer les associés") == "b) Convoquer les associés ;"


def test_une_minuscule_apres_un_chiffre_n_est_pas_un_point_d_enumeration():
    texte = "Le capital est libéré au 1o janvier de chaque année. Suite."
    assert loc.phrase_complete(texte, "libéré au 1o janvier") == \
        "Le capital est libéré au 1o janvier de chaque année."


# ------------------------------------------------------------------------- page

PHRASE = "La durée de la société est de 99 ans à compter de son immatriculation."


def test_la_page_de_la_phrase_est_comptee_a_partir_de_1():
    pages = ["Titre. Autre chose.", "Suite. " + PHRASE]
    assert loc.page_de_la_phrase(pages, PHRASE, 0) == (2, True)
    assert loc.page_de_la_phrase(pages, PHRASE, 1) == (2, True)


def test_la_recherche_commence_a_la_page_du_titre():
    pages = [PHRASE, "Rien.", "Rien non plus."]
    assert loc.page_de_la_phrase(pages, PHRASE, 1) == (2, False), "page 1 ignorée : avant le titre"


def test_phrase_introuvable_rend_la_page_du_titre_non_exacte():
    assert loc.page_de_la_phrase(["Un.", "Deux."], PHRASE, 1) == (2, False)


def test_sans_texte_de_pages_on_rend_la_page_du_titre_non_exacte():
    assert loc.page_de_la_phrase([], PHRASE, 3) == (4, False)


def test_bloc_sans_page_connue_rend_none():
    assert loc.page_de_la_phrase(["x"], PHRASE, None) == (None, False)


def test_un_debut_de_phrase_coupe_par_un_saut_de_page_est_rattrape_par_le_second_essai():
    pages = ["Blabla La durée de la société est de 99 ans à compter", "Page 2 sur 9 de son immatriculation."]
    assert loc.page_de_la_phrase(pages, PHRASE, 0) == (1, True)


# ----------------------------------------------------------------------- chemin


def test_un_sous_titre_est_precede_du_titre_de_son_article():
    blocs = [b(0, "Préambule", "preambule"), b(1, "Article 12 – Direction"),
             b(2, "Révocation pour justes motifs", "section")]
    assert loc.chemin_du_bloc(blocs, blocs[2]) == "Article 12 – Direction › Révocation pour justes motifs"


def test_un_article_n_a_pas_de_parent():
    blocs = [b(1, "Article 11 – Capital"), b(2, "Article 12 – Direction")]
    assert loc.chemin_du_bloc(blocs, blocs[1]) == "Article 12 – Direction"


def test_le_parent_est_l_article_le_plus_proche_avant():
    blocs = [b(1, "Article 1 – A"), b(2, "Article 2 – B"), b(3, "6.1 Sous-titre", "clause")]
    assert loc.chemin_du_bloc(blocs, blocs[2]) == "Article 2 – B › 6.1 Sous-titre"


def test_un_titre_qui_redit_celui_de_l_article_n_est_pas_ecrit_deux_fois():
    blocs = [b(1, "Article 11 – Président"), b(2, "Président", "section")]
    assert loc.chemin_du_bloc(blocs, blocs[1]) == "Article 11 – Président"


def test_un_bloc_avant_tout_article_n_a_pas_de_parent():
    blocs = [b(0, "Préambule", "preambule"), b(1, "Article 1 – A")]
    assert loc.chemin_du_bloc(blocs, blocs[0]) == "Préambule"


def test_un_bloc_sans_titre_a_un_libelle_de_repli_sans_identifiant():
    blocs = [SimpleNamespace(ordre=5, titre="", libelle="", type_bloc="section", texte="", page_debut=0)]
    assert loc.chemin_du_bloc(blocs, blocs[0]) == "Passage sans titre"


# ------------------------------------------------------------------ emplacement


def test_localiser_assemble_phrase_chemin_et_page():
    blocs = [b(1, "Article 3 – Durée", texte="Article 3 – Durée\n" + PHRASE + " Suite.", page=0)]
    e = loc.localiser(blocs, ["Intro.", PHRASE], blocs[0], "est de 99 ans")
    assert (e.phrase, e.chemin, e.page, e.page_exacte) == (PHRASE, "Article 3 – Durée", 2, True)
    assert e.libelle() == "Article 3 – Durée (page 2)"
    assert e.note() == f"« {PHRASE} » — Article 3 – Durée (page 2)"


def test_localiser_garde_la_citation_si_la_phrase_n_est_pas_retrouvee_et_le_dit():
    blocs = [b(1, "Article 3 – Durée", texte="Autre texte entièrement.", page=2)]
    e = loc.localiser(blocs, [], blocs[0], "  la durée\nest   de 99 ans ")
    assert e.phrase == "la durée est de 99 ans"
    assert e.note() == "« la durée est de 99 ans » — Article 3 – Durée (à partir de la page 3)"


def test_note_sans_page_ne_parle_pas_de_page():
    blocs = [b(1, "Article 3 – Durée", texte=PHRASE, page=None)]
    e = loc.localiser(blocs, [], blocs[0], "est de 99 ans")
    assert e.note() == f"« {PHRASE} » — Article 3 – Durée"
