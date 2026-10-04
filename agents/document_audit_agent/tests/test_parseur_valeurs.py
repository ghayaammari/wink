"""Tests du parseur de valeurs. Aucun acces base.

Lancer : python agents/document_audit_agent/tests/test_parseur_valeurs.py

Les cas sont les CHAINES REELLES relevees dans les 16 documents du
coffre-fort (voir `docs/analyse-explication-document/inventaire-valeurs.md`).
C'est la seule facon d'etre sur : un parseur teste sur des cas invariants
raterait exactement le piege qui compte -- `10.7` est un numero d'article, pas
le nombre 10,7.
"""
from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent.parseur_valeurs import (  # noqa: E402
    TYPE_DATE,
    TYPE_DATE_PARTIELLE,
    TYPE_MONTANT,
    TYPE_POURCENTAGE,
    analyser_date,
    analyser_montant,
    normaliser_nombre,
    trouver_dates,
    trouver_montants,
    trouver_nombres,
    trouver_pourcentages,
)

EUR = "\u20ac"


# ==================================================== le piege des numeros d'article

def test_un_numero_d_article_n_est_pas_un_montant():
    """`10.7` est la forme la plus frequente du corpus (74 occurrences) et
    c'est un numero d'article. Le lire 10,7 le comparerait au capital social."""
    for faux in ("10.7", "10.4", "2.1", "9.5", "3.1", "10.10", "9.1"):
        assert trouver_montants(f"Article {faux} - Texte") == [], faux
        assert trouver_pourcentages(f"Article {faux} - Texte") == [], faux


def test_un_nombre_isole_n_est_pas_une_valeur():
    """« 3 parties sur 4 » n'est pas 3 euros. Sans unite ni groupe de
    milliers, une suite de chiffres n'est pas une valeur financiere."""
    assert trouver_montants("les 3 parties et les 2anger") == []
    assert trouver_montants("Article 7") == []


# =================================================== les six ecritures d'un montant

def test_montant_avec_point_decimal_et_euros_en_lettres():
    """16 occurrences dans le corpus : `20000.00 euros`."""
    v = analyser_montant("SAS au capital de 20000.00 euros.")
    assert v is not None and v.type_valeur == TYPE_MONTANT
    assert v.valeur == Decimal("20000.00")
    assert v.ambigu is False, v.motif


def test_montant_avec_quatre_decimales():
    """`20000.0000 euros` : un artefact de formatage, mais la valeur est
    20000. Decimal compare correctement, `Decimal('20000.0000') == Decimal('20000')`."""
    for brut, attendu in (
        ("20000.0000 euros", "20000"),
        ("14000.0000 euros", "14000"),
        ("1040.0000 euros", "1040"),
        ("4000.0000 euros", "4000"),
    ):
        v = analyser_montant(f"une somme de {brut}.")
        assert v is not None, brut
        assert v.valeur == Decimal(attendu), (brut, v.valeur)


def test_montant_avec_espace_de_milliers():
    """`20 000 euros`, 8 occurrences."""
    for brut, attendu in (("20 000 euros", "20000"), ("5 000 euros", "5000"),
                          ("1 000 euros", "1000"), ("123 123 123 123 euros", "123123123123")):
        v = analyser_montant(f"de {brut}")
        assert v is not None, brut
        assert v.valeur == Decimal(attendu), (brut, v.valeur)


def test_montant_avec_signe_euro():
    """Le pacte ecrit le signe, les statuts ecrivent le mot. Les deux doivent
    etre reconnus, et le parseur ne doit jamais supposer l'une des deux
    conventions."""
    v = analyser_montant(f"au capital de 123.00 {EUR},")
    assert v is not None and v.valeur == Decimal("123.00")
    v = analyser_montant("au capital de 123.00 euros,")
    assert v is not None and v.valeur == Decimal("123.00")


def test_montant_avec_virgule_decimale():
    """Forme francaise, absente du corpus actuel mais attendue au rendu."""
    v = analyser_montant("une somme de 20 000,50 euros.")
    assert v is not None and v.valeur == Decimal("20000.50"), v.valeur


def test_montant_avec_espace_insecable():
    """L'espace insecable est invisible a l'ecran mais casse un parseur
    qui ne la normalise pas. Le corpus en compte (aucune espace fine)."""
    v = analyser_montant(f"de 20\u00a0000{EUR}")
    assert v is not None and v.valeur == Decimal("20000"), v


def test_zero_est_un_montant_valide():
    """`0.00 euros` apparait 6 fois : un apport de zero est un fait, pas une
    absence. Le refuser ferait perdre une anomalie reelle."""
    v = analyser_montant("apport de 0.00 euros")
    assert v is not None and v.valeur == Decimal("0.00")


# ================================================================== pourcentages

def test_pourcentage_avec_deux_decimales():
    """66 occurrences de `%` dans le corpus, sous la forme `70.00 %`."""
    v = trouver_pourcentages("Associés Fondateurs : Logo life : 70.00 %")
    assert len(v) == 1
    assert v[0].valeur == Decimal("70.00")
    assert v[0].type_valeur == TYPE_POURCENTAGE


def test_pourcentage_entier_avec_espace():
    assert trouver_pourcentages("il détient 90 % du capital")[0].valeur == Decimal("90")
    assert trouver_pourcentages("il détient 90% du capital")[0].valeur == Decimal("90")


def test_pourcentage_en_toutes_lettres():
    assert trouver_pourcentages("il détient 90 pour cent du capital")[0].valeur == Decimal("90")


# ====================================================================== les dates

def test_date_iso():
    """8 occurrences : `2026-09-30`, `2026-09-20`…"""
    assert analyser_date("Fait le 2026-09-30") == date(2026, 9, 30)
    assert analyser_date("le certificat établi le 2026-09-20 par la banque") == date(2026, 9, 20)


def test_date_francaise():
    """13 occurrences : `24/09/2026`, `01/10/2026`…"""
    assert analyser_date("né(e) le 24/09/2026") == date(2026, 9, 24)
    assert analyser_date("signé le 01/10/2026") == date(2026, 10, 1)


def test_date_en_toutes_lettres_avec_annee():
    assert analyser_date("en date du 10 septembre 2026") == date(2026, 9, 10)


def test_date_en_toutes_lettres_sans_annee_est_refusee():
    """`1er janvier` et `31 décembre` sont dans le corpus. On ne peut pas
    inventer une annee : le controle doit le savoir, pas le deviner."""
    dates = trouver_dates("L'exercice social commence le 1er janvier et finit le 31 décembre")
    partielles = [d for d in dates if d.type_valeur == TYPE_DATE_PARTIELLE]
    assert len(partielles) == 2, [(d.brut, d.type_valeur) for d in dates]
    assert all(d.valeur is None for d in partielles)
    assert all("année" in (d.motif or "") for d in partielles)
    assert analyser_date("commence le 1er janvier") is None


def test_une_date_inexistante_est_signalee_pas_levee():
    for invalide in ("2026-02-30", "2026-13-01", "32/01/2026"):
        dates = [d for d in trouver_dates(invalide) if d.type_valeur == TYPE_DATE]
        assert dates, invalide
        assert dates[0].valeur is None and dates[0].ambigu, invalide


def test_les_dates_sont_triees_par_position():
    texte = "signé le 01/10/2026, début le 2026-09-30, fin le 2026-12-31."
    positions = [d.debut for d in trouver_dates(texte)]
    assert positions == sorted(positions)


# =============================================================== position et isolement

def test_le_parseur_renvoie_la_position():
    """Le controle doit pouvoir dire *ou* il a trouve la valeur, pour la
    rattacher au bloc et donc a l'ecran de redaction."""
    texte = "La Société est une SAS au capital de 20000.00 euros, immatriculée au RCS."
    v = trouver_montants(texte)[0]
    assert texte[v.debut:v.fin].strip() == "20000.00 euros", (v.debut, v.fin)
    assert v.debut < v.fin


def test_plusieurs_montants_dans_un_texte_sont_tous_trouves():
    texte = "apport de 14000.0000 euros et un second apport de 7280.0000 euros"
    v = trouver_montants(texte)
    assert [str(x.valeur) for x in v] == ["14000.0000", "7280.0000"], [x.brut for x in v]


def test_un_montant_ne_doit_pas_manger_le_numero_d_article_voisin():
    texte = "Article 7 - Capital social\nLe capital est fixé à 20000.00 euros."
    v = trouver_montants(texte)
    assert len(v) == 1 and v[0].valeur == Decimal("20000.00"), [x.brut for x in v]


# =================================================== l'ambiguite est signalee

def test_un_point_sans_groupe_ni_unite_est_ambigu():
    """`1.234` peut etre 1,234 ou 1234. On signale, on ne choisit pas."""
    valeur, ambigu, motif = normaliser_nombre("1.234")
    assert ambigu is True
    assert motif and "separateur" in motif


def test_une_ambiguite_na_jamais_produit_de_fausse_alerte():
    """Un montant ambigu est renvoye avec `ambigu=True` : le controle decide
    de le signaler ou non, mais l'information existe."""
    v = analyser_montant("un montant de 1.234 euros")
    assert v is not None and v.ambigu is True
    v = analyser_montant("un montant de 20 000 euros")
    assert v is not None and v.ambigu is False, v.motif


def test_une_absence_est_toujours_explicable():
    for vide in ("", "   ", "aucun chiffre", "euros"):
        valeur, _ambigu, motif = normaliser_nombre(vide)
        assert valeur is None
        assert motif, vide


# ================================================ nombres bruts (comptages)

def test_les_nombres_bruts_servent_aux_comptages():
    """Un controle peut vouloir compter, sans typographie financiere. Les
    numeros d'article y apparaissent, et c'est voulu."""
    nombres = trouver_nombres("l'article 7 prevoit 3 cas et 2 exceptions")
    assert [n.brut for n in nombres] == ["7", "3", "2"]


def test_nombres_avec_espaces_de_milliers_sans_unite():
    """`20 000` apparait 5 fois sans unite dans le corpus. Il doit rester un
    candidat : c'est un montant, meme si l'unite n'a pas ete imprimee."""
    v = trouver_montants("le capital est de 20 000")
    assert len(v) == 1 and v[0].valeur == Decimal("20000")


# ================================================= le corpus reel, en un test

def test_le_corpus_reel_entier_est_bien_lu():
    """Toutes les formes relevees dans les 16 documents, en une passe.
    Un seul oubli ici se verrait sur un document reel."""
    corpus = [
        # (texte, nombre de montants, nombre de pourcentages, nombre de dates)
        ("SAS au capital de 20000.00 euros.", 1, 0, 0),
        (f"un apport de 123.00 {EUR},", 1, 0, 0),
        ("une somme totale de 14000.0000 euros", 1, 0, 0),
        ("libéré à hauteur de 7280.0000 euros", 1, 0, 0),
        ("3 actions de 5000.00 euros de valeur nominale chacune", 1, 0, 0),
        ("au capital de 20 000 euros", 1, 0, 0),
        ("au capital de 5 000 euros", 1, 0, 0),
        ("au capital de 1 000 euros", 1, 0, 0),
        ("une somme de 0.00 euros", 1, 0, 0),
        ("Associés : Logo life : 70.00 %", 0, 1, 0),
        ("Ahmed ali : 20.00 %", 0, 1, 0),
        ("Fait à Paris, le 2026-09-30 en 4 exemplaires.", 0, 0, 1),
        ("certificat du dépositaire établi le 2026-09-20", 0, 0, 1),
        ("né(e) le 24/09/2026", 0, 0, 1),
        ("L'exercice commence le 1er janvier et finit le 31 décembre", 0, 0, 2),
        ("Article 10.7 - Stipulations diverses", 0, 0, 0),
        ("2.1 Cessions libres", 0, 0, 0),
        ("aux termes de l'article 9.5 du pacte", 0, 0, 0),
    ]
    for texte, nb_montants, nb_pct, nb_dates in corpus:
        obtenus = (
            len(trouver_montants(texte)),
            len(trouver_pourcentages(texte)),
            len(trouver_dates(texte)),
        )
        assert obtenus == (nb_montants, nb_pct, nb_dates), (
            f"{texte!r} : {obtenus} au lieu de {(nb_montants, nb_pct, nb_dates)}"
        )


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
