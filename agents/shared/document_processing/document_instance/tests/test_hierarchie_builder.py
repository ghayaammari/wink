"""Tests du rattachement des blocs au gabarit. Aucun acces base.

Lancer : python agents/shared/document_processing/document_instance/tests/test_hierarchie_builder.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(RACINE))

from agents.shared.document_processing.document_instance.bloc import (  # noqa: E402
    TYPE_ARTICLE,
    TYPE_CLAUSE,
    TYPE_PREAMBULE,
    TYPE_SECTION,
    BlocAudit,
)
from agents.shared.document_processing.document_instance.hierarchie_builder import (  # noqa: E402
    AMBIGU,
    ORPHELIN,
    Candidat,
    attribuer,
    titre_sans_numero,
)


def bloc(titre: str, type_bloc: str = TYPE_ARTICLE, **kwargs) -> BlocAudit:
    return BlocAudit(
        ordre=0, libelle=titre, type_bloc=type_bloc, titre=titre, texte=titre,
        page_debut=1, trouve_dans_pdf=True, **kwargs,
    )


# ------------------------------------------------------------- normalisation

def test_titre_sans_numero_accepte_tous_les_separateurs():
    assert titre_sans_numero("Article 9 \u2013 Transmission") == "Transmission"
    assert titre_sans_numero("Article 9 - Transmission") == "Transmission"
    assert titre_sans_numero("Article 9 \u2014 Transmission") == "Transmission"
    assert titre_sans_numero("Article 9. Engagements") == "Engagements"
    assert titre_sans_numero("Transmission") == "Transmission"
    assert titre_sans_numero("") == ""


# ------------------------------------------------- le numero ne sert a rien

def test_le_titre_resout_le_decalage_de_rang():
    """Le piege central : « Article 8 » ne designe PAS titre_article_8."""
    blocs = [bloc("Article 8 \u2013 Forme des actions")]
    candidats = [
        Candidat(titre="Forme", code_section="forme"),
        Candidat(titre="Forme des actions", code_section="forme_actions"),
        Candidat(titre="Forme", code_section="titre_article_1", article_reference="1", ordre_gabarit=1.0),
        Candidat(titre="Forme des actions", code_section="titre_article_11", article_reference="11", ordre_gabarit=28.0),
    ]
    attribuer(blocs, candidats)
    assert blocs[0].code_section == "titre_article_11", blocs[0].code_section
    assert blocs[0].article_reference == "11"


def test_une_ancre_et_la_section_de_contenu_ne_se_collisionnent_pas():
    """« Article 1 - Forme » ne doit pas se confondre avec la section « forme »."""
    blocs = [bloc("Article 1 \u2013 Forme")]
    candidats = [
        Candidat(titre="Forme", code_section="forme"),
        Candidat(titre="Forme", code_clause="forme"),
        Candidat(titre="Forme", code_section="titre_article_1", article_reference="1"),
    ]
    attribuer(blocs, candidats)
    assert blocs[0].code_section == "titre_article_1", blocs[0].code_section
    assert blocs[0].cliquable
    assert not blocs[0].notes


def test_forme_et_forme_des_actions_ne_se_confondent_pas():
    blocs = [bloc("Article 1 \u2013 Forme"), bloc("Article 11 \u2013 Forme des actions")]
    candidats = [
        Candidat(titre="Forme", code_section="titre_article_1", article_reference="1"),
        Candidat(titre="Forme des actions", code_section="titre_article_11", article_reference="11"),
    ]
    attribuer(blocs, candidats)
    assert blocs[0].code_section == "titre_article_1"
    assert blocs[1].code_section == "titre_article_11"


# ------------------------------------------------------------- faux jumeau

def test_section_et_clause_de_meme_nom_ne_sont_pas_une_ambiguite():
    """`cessions_libres_chapeau` est un code_section ET un code_clause."""
    blocs = [bloc("2.1 Cessions libres", type_bloc=TYPE_SECTION)]
    candidats = [
        Candidat(titre="2.1 Cessions libres", code_section="cessions_libres_chapeau", article_reference="2"),
        Candidat(titre="2.1 Cessions libres", code_clause="cessions_libres_chapeau"),
    ]
    attribuer(blocs, candidats)
    assert blocs[0].code_section == "cessions_libres_chapeau"
    assert blocs[0].code_clause == "cessions_libres_chapeau"
    assert blocs[0].article_reference == "2"
    assert not blocs[0].notes, blocs[0].notes


def test_deux_clauses_differentes_reste_une_ambiguite():
    blocs = [bloc("Préambule", type_bloc=TYPE_SECTION)]
    candidats = [
        Candidat(titre="Préambule", code_section="preambule_avec_investisseurs"),
        Candidat(titre="Préambule", code_section="preambule_sans_investisseurs"),
    ]
    attribuer(blocs, candidats)
    assert blocs[0].code_section is None
    assert not blocs[0].cliquable
    assert any(AMBIGU in n for n in blocs[0].notes)
    # l'ambiguite est signalee ET nommee : l'utilisateur doit pouvoir trancher
    assert "preambule_avec_investisseurs" in " ".join(blocs[0].notes)
    assert "preambule_sans_investisseurs" in " ".join(blocs[0].notes)


def test_titre_inconnu_signale_orphelin():
    blocs = [bloc("Article 99 \u2013 Article qui nexiste pas")]
    attribuer(blocs, [Candidat(titre="Forme", code_section="titre_article_1")])
    assert blocs[0].code_section is None
    assert any(ORPHELIN in n for n in blocs[0].notes)


# ------------------------------------------------------------------ divers

def test_le_preambule_nest_jamais_rattache():
    blocs = [bloc("", type_bloc=TYPE_PREAMBULE), bloc("Article 1 \u2013 Forme")]
    attribuer(blocs, [Candidat(titre="Forme", code_section="titre_article_1")])
    assert blocs[0].code_section is None
    assert blocs[1].code_section == "titre_article_1"


def test_normalisation_tirets_et_accents_dans_le_rattachement():
    blocs = [bloc("Article 7 \u2013 D\u00e9nomination sociale")]
    candidats = [Candidat(titre="D\u00e9nomination sociale", code_section="titre_article_3")]
    attribuer(blocs, candidats)
    assert blocs[0].code_section == "titre_article_3"


def test_une_seule_clause_par_bloc_deux_blocs_declaes_differents():
    blocs = [bloc("9.1 Exclusivit\u00e9", type_bloc=TYPE_CLAUSE), bloc("9.2 Non-concurrence", type_bloc=TYPE_CLAUSE)]
    candidats = [
        Candidat(titre="9.1 Exclusivit\u00e9", code_clause="exclusivite"),
        Candidat(titre="9.2 Non-concurrence", code_clause="non_concurrence"),
    ]
    attribuer(blocs, candidats)
    assert blocs[0].code_clause == "exclusivite"
    assert blocs[1].code_clause == "non_concurrence"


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
