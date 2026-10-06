"""Tests des comparateurs partagés. Aucun accès base.

Lancer : python agents/document_audit_agent/tests/test_compareurs.py

Ces fonctions sont la pièce la plus risquée de C-04/C-05/C-06 : si elles se
trompent, les contrôles produisent des faux signalements — le pire mode de
défaillance possible, parce que l'utilisateur cesse alors de lire le rapport.

Trois exigences, testées ici :

1. **ne pas crier au moindre écart** — ordre des mots, ponctuation, espaces
   insécables, casse, accents ne sont pas des divergences ;
2. **dire « je ne sais pas » plutôt que « c'est faux »** — c'est le cas
   `non_comparable`, qui n'est pas une anomalie ;
3. **reconnaître une valeur jamais saisie pour ce qu'elle est** — un
   placeholder n'est pas une valeur illisible.
"""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent.compareurs import (  # noqa: E402
    DIFFERENT,
    EGAL,
    NON_COMPARABLE,
    comparer_adresse,
    comparer_forme_juridique,
    comparer_nombre,
    comparer_texte,
    est_placeholder,
    extraire_duree,
    extraire_repartition,
    jetons,
    normaliser,
)


# --------------------------------------------------------------- normalisation

def test_la_normalisation_ne_depend_ni_de_la_casse_ni_des_accents():
    assert normaliser("SAS") == normaliser("sas")
    assert normaliser("Société par Actions Simplifiée") == normaliser(
        "societe par actions simplifiee"
    )


def test_les_apostrophes_typographiques_ne_creent_pas_de_difference():
    assert normaliser("raison d'être") == normaliser("raison d etre")


def test_les_espaces_contractes_sont_reduits():
    assert normaliser("Wink   SAS") == "wink sas"


def test_les_espaces_insécables_ne_creent_pas_de_difference():
    assert normaliser("20\u00a0000") == normaliser("20 000")


# -------------------------------------------------------------- placeholders

def test_les_placeholders_du_moteur_sont_reconnus():
    """Les variantes réelles du corpus, pas une seule."""
    for valeur in (
        "(capital social non renseigné)",
        "(siège social non renseigné)",
        "(durée non renseignée)",
        "(nombre d'actions non renseigné)",
        "(activité envisagée par la Société non renseignée)",
    ):
        assert est_placeholder(valeur), valeur


def test_une_mention_de_moteur_n_est_pas_un_placeholder_de_valeur():
    """`(article non inclus dans les statuts)` existe aussi dans le corpus, mais
    ce n'est PAS une donnée manquante : c'est le moteur qui dit qu'un article
    facultatif n'a pas été inclus. Le confondre ferait crier « jamais
    renseigné » sur une information parfaitement renseignée."""
    assert not est_placeholder("(article non inclus dans les statuts)")


def test_une_vraie_valeur_n_est_pas_un_placeholder():
    for valeur in ("20000.00", "Wink", "12 ans", "non renseigné", "Paris"):
        assert not est_placeholder(valeur), valeur


def test_un_vide_n_est_pas_un_placeholder():
    assert not est_placeholder(None)
    assert not est_placeholder("")


# -------------------------------------------------------------- comparaison

def test_deux_chaines_identiques_sont_egales():
    assert comparer_texte("Wink", "Wink").egal


def test_un_reordonnancement_de_nom_est_egal():
    """`AMMARI Ghaya` et `ghaya ammari` sont la même personne. C'est la
    normalisation qui évite un faux signalement sur tous les dossiers."""
    assert comparer_texte("AMMARI Ghaya", "ghaya ammari").egal


def test_un_nom_different_est_une_divergence():
    resultat = comparer_texte("Wink", "Loong")
    assert resultat.different
    assert resultat.motif, "une divergence doit dire ce qui diffère"


def test_l_ordre_des_mots_ne_sauve_pas_une_vraie_difference():
    assert comparer_texte("Wink Paris", "Wink Lyon").different


def test_une_valeur_absente_est_non_comparable_et_non_divergente():
    """C'est LA distinction centrale : pas de donnée, ce n'est pas une
    divergence. Confondre les deux transformerait chaque dossier sans profil
    en dossier en erreur."""
    for profil, document in ((None, "Wink"), ("Wink", None), (None, None)):
        assert comparer_texte(profil, document).non_comparable


def test_un_placeholder_est_non_comparable():
    resultat = comparer_texte("Wink", "(siège social non renseigné)")
    assert resultat.non_comparable
    assert not resultat.different


# ---------------------------------------------------------- formes juridiques

def test_les_synonymes_de_forme_juridique_sont_reconnus():
    """Sans cette table, C-04 signalerait une divergence sur la donnée la
    plus stable d'un dossier : `SAS` contre `par actions simplifiée`."""
    assert comparer_forme_juridique("SAS", "par actions simplifiée").egal
    assert comparer_forme_juridique("sarl", "Société à responsabilité limitée").egal
    assert comparer_forme_juridique("SASU", "société par actions simplifiée unipersonnelle").egal


def test_deux_formes_juridiques_differentes_sont_divergentes():
    assert comparer_forme_juridique("SAS", "SARL").different


def test_une_forme_hors_table_est_non_comparable_et_jamais_divergente():
    """Hors table, le contrôle refuse de conclure. C'est la décision la plus
    importante du fichier : une table courte produit des « non comparable »,
    une table longue produirait des faux signalements que personne ne peut
    contester."""
    resultat = comparer_forme_juridique("SA cooperative", "forme inconnue")
    assert resultat.non_comparable
    assert not resultat.different


# ------------------------------------------------------------------ adresse

def test_une_adresse_jsonb_et_une_adresse_imprimee_sont_egales():
    """Le cas réel du coffre-fort : le profil stocke un dictionnaire, le
    document imprime une chaîne à plat, dans un ordre différent."""
    profil = {
        "ville": "Ben arous",
        "ligne1": "12 mhamdia",
        "ligne2": "idk",
        "code_postal": "10241",
    }
    document = "12 mhamdia, idk, 10241 Ben arous"
    assert comparer_adresse(profil, document).egal


def test_une_adresse_differente_est_divergente():
    assert comparer_adresse({"ville": "Paris"}, "12 mhamdia, Ben arous").different


def test_une_adresse_vide_ne_produit_pas_de_divergence():
    assert comparer_adresse({}, "12 mhamdia").non_comparable
    assert comparer_adresse(None, None).non_comparable


# ------------------------------------------------------------------- nombres

def test_deux_nombres_ecrits_differement_sont_egaux():
    """`20000.00`, `20 000` et `20000` sont le même nombre. Le coffre-fort
    contient les trois écritures dans le même dossier."""
    assert comparer_nombre(Decimal("20000.00"), "20 000").egal
    assert comparer_nombre(Decimal("20000.00"), "20000").egal
    assert comparer_nombre(Decimal("20000.00"), "20\u00a0000").egal


def test_deux_nombres_reellement_differents_sont_divergents():
    assert comparer_nombre(Decimal("20000.00"), "25000").different


def test_une_virgule_decimale_est_acceptee():
    assert comparer_nombre(Decimal("70.00"), "70,00").egal


def test_un_texte_non_numerique_est_non_comparable():
    assert comparer_nombre(Decimal("20000"), "à déterminer").non_comparable
    assert comparer_nombre(Decimal("20000"), "(capital non renseigné)").non_comparable


def test_un_nombre_ne_ressemble_pas_a_un_autre():
    """Le piège mesuré : `10.7`, `10.4` et `2.1` sont des numéros d'article,
    pas des décimales. Un article ne vaut pas un pourcentage."""
    assert comparer_nombre(Decimal("10.7"), "10.4").different


# ---------------------------------------------------- nombres : la tolérance

CENTIME = Decimal("0.01")


def test_sans_tolerance_un_centime_d_ecart_est_une_divergence():
    """Le défaut est STRICT : le comportement d'avant la tolérance ne change pas."""
    assert comparer_nombre(Decimal("20000.00"), "20000.01").different


def test_avec_tolerance_un_centime_d_ecart_est_egal():
    """L'arrondi de lecture du PDF produit un centime qui n'est pas un
    changement de capital."""
    assert comparer_nombre(Decimal("20000.00"), "20000.01", tolerance=CENTIME).egal
    assert comparer_nombre(Decimal("20000.01"), "20000.00", tolerance=CENTIME).egal


def test_la_tolerance_est_inclusive_et_ne_va_pas_plus_loin():
    """`<=` : exactement un centime passe, un centime et demi non."""
    assert comparer_nombre(Decimal("100.00"), "100.01", tolerance=CENTIME).egal
    assert comparer_nombre(Decimal("100.00"), "100.02", tolerance=CENTIME).different


def test_un_vrai_ecart_reste_une_divergence_avec_tolerance():
    assert comparer_nombre(Decimal("20000"), "25000", tolerance=CENTIME).different


def test_un_entier_sans_tolerance_ne_tolere_aucun_ecart():
    """Nombre d'actions, durée : 1 d'écart est un vrai écart, pas du bruit."""
    assert comparer_nombre(Decimal("1000"), "1001").different


def test_la_tolerance_ne_change_pas_les_cas_non_comparables():
    assert comparer_nombre(Decimal("1"), "à déterminer", tolerance=CENTIME).non_comparable
    assert comparer_nombre(None, "1", tolerance=CENTIME).non_comparable
    assert comparer_nombre(Decimal("1"), None, tolerance=CENTIME).non_comparable


def test_une_tolerance_negative_est_refusee():
    import pytest

    with pytest.raises(ValueError):
        comparer_nombre(Decimal("1"), "1", tolerance=Decimal("-0.01"))


# -------------------------------------------------------------------- durées

def test_les_durees_sont_extraites():
    assert extraire_duree("12 ans") == (Decimal("12"), "annee")
    assert extraire_duree("2ans") == (Decimal("2"), "annee")
    assert extraire_duree("3 mois") == (Decimal("3"), "mois")
    assert extraire_duree("6 mois") == (Decimal("6"), "mois")
    assert extraire_duree("30 jours") == (Decimal("30"), "jour")


def test_une_duree_sans_unite_herite_de_annees():
    assert extraire_duree("12") == (Decimal("12"), "annee")


def test_indeterminee_n_est_pas_une_duree():
    """C'est un CHOIX, pas une donnée manquante. Le contrôle doit pouvoir le
    dire au lieu de le comparer à un nombre."""
    assert extraire_duree("indéterminée") is None
    assert extraire_duree("(durée non renseignée)") is None
    assert extraire_duree("") is None
    assert extraire_duree(None) is None


# ---------------------------------------------------------------- répartition

def test_la_repartition_multi_lignes_est_decomposee():
    """Le format réel du coffre-fort."""
    texte = "ghaya ammari : 70.00 %\nAhmed ali : 20.00 %\nLogo life : 10.00 %"
    parts = extraire_repartition(texte)
    assert len(parts) == 3
    assert [p.nom for p in parts] == ["ghaya ammari", "Ahmed ali", "Logo life"]
    assert [p.pourcentage for p in parts] == [
        Decimal("70.00"),
        Decimal("20.00"),
        Decimal("10.00"),
    ]


def test_une_repartition_sans_le_symbole_pourcentage_est_luie():
    parts = extraire_repartition("ghaya ammari : 70\nAhmed ali : 30")
    assert len(parts) == 2
    assert parts[0].pourcentage == Decimal("70")


def test_les_deuxpoints_d_un_nom__plus_long_ne_cassent_pas_la_lecture():
    parts = extraire_repartition("Logo life : SAS : 100.00 %")
    assert len(parts) == 1
    assert parts[0].nom == "Logo life : SAS"
    assert parts[0].pourcentage == Decimal("100.00")


def test_une_repartition_non_decomposable_ne_produit_pas_de_part_fantome():
    for texte in (None, "", "à déterminer", "(capital non renseigné)", "ghaya ammari"):
        assert extraire_repartition(texte) == [], texte


# -------------------------------------------------------------------- jetons

def test_les_mots_trop_courts_sont_ignores():
    """Un `S` isolé ou un `x` ne doivent pas porter de signification."""
    assert jetons("A B C") == set()
    assert "mhamdia" in jetons("12 mhamdia")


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
