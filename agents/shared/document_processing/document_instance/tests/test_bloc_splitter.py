"""Tests du decoupage. `assert` simple, aucun pytest dans le projet.

Lancer : `python agents/shared/document_processing/document_instance/tests/test_bloc_splitter.py`

Les cas couvrent les 4 regles du decoupage et le piege reel mesure sur le pacte
(« Article 1 » imprime deux fois avec deux tirets differents).
"""
from __future__ import annotations

import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(RACINE))

from agents.shared.document_processing.document_instance.bloc import (  # noqa: E402
    ANOMALIE_TITRE_ABSENT,
    ANOMALIE_TITRE_DUPLIQUE,
    TYPE_ARTICLE,
    TYPE_CLAUSE,
    TYPE_PREAMBULE,
    TYPE_SECTION,
)
from agents.shared.document_processing.document_instance.bloc_splitter import (  # noqa: E402
    AncreInvalideError,
    splitter,
)
from agents.shared.document_processing.document_instance.pdf_text_extractor import (  # noqa: E402
    ExtractionPdf,
    _canoniser,
    canoniser,
    est_recherchable,
)


# Fabriquer une ExtractionPdf a la main est autorise ICI, dans les tests : on
# teste `splitter`, pas `extraire`, et on ne rend aucun PDF. Un PDF de test
# reel passe par `extraire`, jamais par ce chemin -- cf. la regle de maintenance
# du projet ("ne jamais valider un rendu avec des donnees construites a la main").


@dataclass
class _Ancre:
    libelle: str
    page: int
    ordre: int


def fabrication(texte: str, ancres: list[tuple[str, int]]) -> ExtractionPdf:
    canonique, index = _canoniser(texte)
    return ExtractionPdf(
        texte=texte,
        texte_canonique=canonique,
        index_canonique=index,
        pages=[texte],
        ancres=[_Ancre(libelle=libelle, page=page, ordre=ordre)
                for ordre, (libelle, page) in enumerate(ancres)],
    )


# --------------------------------------------------------------- canonisation

def test_canoniser_unifie_tirets_apostrophes_accents():
    assert canoniser("Article 1 \u2013 Objet") == "article 1 - objet"
    assert canoniser("Article 1 - Objet") == "article 1 - objet"
    assert canoniser("Article 1 \u2014 Objet") == "article 1 - objet"
    assert canoniser("d\u2019action") == canoniser("d'action")
    assert canoniser("D\u00e9nomination") == canoniser("Denomination")
    assert canoniser("Article\u00a07") == "article 7"
    # compose et decompose doivent donner le meme resultat
    assert canoniser("\u00e9") == canoniser("e\u0301") == "e"


def test_canoniser_fuse_les_espaces():
    assert canoniser("Article    7") == "article 7"
    assert canoniser("  Article 7  ") == "article 7"
    assert canoniser("Article\t7") == "article 7"
    # la ponctuation devient un espace, donc ne colle pas deux mots
    assert canoniser("Article(7)") == "article 7"


def test_est_recherchable():
    assert est_recherchable(canoniser("Article 7"))
    assert not est_recherchable(canoniser(""))
    assert not est_recherchable(canoniser("   "))
    assert not est_recherchable(canoniser("\u2013"))
    assert not est_recherchable(canoniser("()"))


# ------------------------------------------------------------------ classement

def test_classement_par_libelle():
    blocs = splitter(fabrication("contenu", [("Article 7 - Capital social", 0)]))
    assert blocs[-1].type_bloc == TYPE_ARTICLE
    assert blocs[-1].numero_affiche == "7"

    blocs = splitter(fabrication("contenu", [("2.1 Cessions libres", 0)]))
    assert blocs[-1].type_bloc == TYPE_CLAUSE
    assert blocs[-1].numero_affiche == "2.1"

    blocs = splitter(fabrication("contenu", [("9.5.1 Promesse de vente", 0)]))
    assert blocs[-1].type_bloc == TYPE_CLAUSE
    assert blocs[-1].numero_affiche == "9.5.1"

    blocs = splitter(fabrication("contenu", [("Clause d'agr\u00e9ment", 0)]))
    assert blocs[-1].type_bloc == TYPE_SECTION
    assert blocs[-1].numero_affiche is None


# ------------------------------------------------------- regle 1 : sequentielle

def test_regle_1_recherche_sequentielle():
    """Un titre cite dans le corps d'un article NE DOIT PAS servir d'ancre."""
    texte = (
        "Statuts\n"
        "Article 1 - Forme\n"
        "La Societe adopte la forme d'une societe par actions simplifiee.\n"
        "Article 2 - Objet\n"
        "La Societe a pour objet l'edition de logiciels.\n"
    )
    blocs = splitter(
        fabrication(texte, [("Article 1 - Forme", 0), ("Article 2 - Objet", 0)])
    )
    assert len(blocs) == 3, [b.libelle for b in blocs]
    assert blocs[0].type_bloc == TYPE_PREAMBULE
    assert "Statuts" in blocs[0].texte
    assert "forme d'une societe par actions" in blocs[1].texte
    assert "l'edition de logiciels" in blocs[2].texte
    # l'article 1 ne contient que son propre texte
    assert "l'edition de logiciels" not in blocs[1].texte
    assert all(b.trouve_dans_pdf for b in blocs)


def test_regle_1_prefixe_forme_et_forme_des_actions():
    """Seul couple de prefixe mesure dans les ancres des statuts."""
    texte = (
        "Article 1 - Forme\n"
        "La Societe est une societe par actions simplifiee.\n"
        "Article 8 - Forme des actions\n"
        "Les actions sont nominatives.\n"
    )
    blocs = splitter(
        fabrication(texte, [("Article 1 - Forme", 0), ("Article 8 - Forme des actions", 0)])
    )
    assert len(blocs) == 2, [b.libelle for b in blocs]
    assert "Les actions sont nominatives" in blocs[1].texte
    assert "nomina" not in blocs[0].texte


# ------------------------------------------- regle 2 : absent declare, pas decale

def test_regle_2_titre_absent_est_declare_et_n_decale_pas():
    texte = (
        "Article 1 - Forme\n"
        "contenu un.\n"
        "Article 2 - Objet\n"
        "contenu deux.\n"
    )
    blocs = splitter(
        fabrication(
            texte,
            [("Article 1 - Forme", 0), ("Article 9 - Inexistant", 0), ("Article 2 - Objet", 0)],
        )
    )
    absents = [b for b in blocs if b.anomalie == ANOMALIE_TITRE_ABSENT]
    assert len(absents) == 1, [b.anomalie for b in blocs]
    assert absents[0].libelle == "Article 9 - Inexistant"
    assert absents[0].texte == ""
    assert absents[0].page_debut is None
    assert absents[0].trouve_dans_pdf is False
    # le curseur n'a pas avance : l'article 2 est bien retrouve...
    dernier = blocs[-1]
    assert dernier.libelle == "Article 2 - Objet"
    assert dernier.trouve_dans_pdf
    assert "contenu deux." in dernier.texte
    # ...et l'article 1 ne s'etire pas jusqu'a lui
    premier = blocs[0]
    assert premier.libelle == "Article 1 - Forme"
    assert "contenu un." in premier.texte
    assert "contenu deux." not in premier.texte


# --------------------------------------------- regle 3 : ancre non cherchable

def test_regle_3_libelle_non_cherchable_refuse():
    for invalide in ["", "   ", "\u2013", "()", "\u00a0", " - "]:
        try:
            splitter(fabrication("Article 1 - Forme", [(invalide, 0)]))
        except AncreInvalideError:
            continue
        raise AssertionError(f"une ancre non cherchable ({invalide!r}) aurait du etre refusee")


def test_regle_3_une_seule_mauvaise_ancre_refuse_tout():
    """Plutot qu'un decoupage faux, une erreur explicite."""
    try:
        splitter(
            fabrication(
                "Article 1 - Forme\ncontenu.\n",
                [("Article 1 - Forme", 0), ("\u2013", 1)],
            )
        )
    except AncreInvalideError as exc:
        assert "page 2" in str(exc), exc
        return
    raise AssertionError("le decoupage aurait du etre refuse")


# ---------------------------------------------------- regle 4 : ordre incoherent

def test_regle_4_ordre_incoherent_signale():
    texte = "Article 1 - Forme\nArticle 2 - Objet\n"
    blocs = splitter(
        fabrication(
            texte,
            [("Article 1 - Forme", 0), ("Article 1 - Forme", 0), ("Article 2 - Objet", 0)],
        )
    )
    doublon = [b for b in blocs if b.anomalie == ANOMALIE_TITRE_DUPLIQUE]
    assert len(doublon) == 1, [b.anomalie for b in blocs]
    assert doublon[0].occurrences_libelle == 2
    assert doublon[0].notes, "une duplication doit etre expliquee dans les notes"
    assert not [b for b in blocs if b.anomalie == ANOMALIE_TITRE_ABSENT]


def test_titre_duplique_avec_deux_tirets_comme_le_pacte():
    """Cas reel mesure : « Article 1 - » et « Article 1 – » dans le meme PDF."""
    texte = (
        "Article 1 - Objet du pacte et d\u00e9finitions\n"
        "premiere partie.\n"
    )
    blocs = splitter(
        fabrication(
            texte,
            [
                ("Article 1 - Objet du pacte et d\u00e9finitions", 0),
                ("Article 1 \u2013 Objet du pacte et d\u00e9finitions", 0),
            ],
        )
    )
    assert len(blocs) == 1, [b.libelle for b in blocs]  # pas de preambule : ancre en 0
    assert blocs[0].anomalie == ANOMALIE_TITRE_DUPLIQUE
    assert blocs[0].occurrences_libelle == 2
    assert blocs[0].trouve_dans_pdf
    assert blocs[0].type_bloc == TYPE_ARTICLE


# -------------------------------------------------------------- preambule

def test_preambule_precede_la_premiere_ancre():
    texte = "Statuts\nWink, societe par actions simplifiee\nArticle 1 - Forme\nSAS.\n"
    blocs = splitter(fabrication(texte, [("Article 1 - Forme", 0)]))
    assert blocs[0].type_bloc == TYPE_PREAMBULE
    assert "societe par actions simplifiee" in blocs[0].texte
    assert "SAS." not in blocs[0].texte
    # le bloc contient son propre titre : c'est ce que le PDF imprime
    assert blocs[1].titre == "Article 1 - Forme"
    assert blocs[1].texte == "Article 1 - Forme\nSAS.\n"
    assert blocs[1].texte.split("\n", 1)[1].strip() == "SAS."  # ... le corps seul


def test_le_bloc_texte_contient_son_titre():
    """Choix explicite : on rend ce que le PDF imprime, titre inclus."""
    texte = "Article 2 - Capital social\n50 000 \u20ac.\n"
    blocs = splitter(fabrication(texte, [("Article 2 - Capital social", 0)]))
    assert blocs[0].texte.startswith(blocs[0].titre)
    assert blocs[0].titre in blocs[0].texte


def test_aucune_ancre_localisee_le_document_entier_en_preambule():
    texte = "contenu sans aucun titre reconnu"
    blocs = splitter(fabrication(texte, [("Article 1 - Absent", 0)]))
    assert blocs[0].type_bloc == TYPE_PREAMBULE
    assert blocs[0].texte == texte
    assert blocs[0].notes
    assert blocs[1].anomalie == ANOMALIE_TITRE_ABSENT


def test_document_sans_signet():
    blocs = splitter(fabrication("texte seul, aucun signet", []))
    assert len(blocs) == 1
    assert blocs[0].type_bloc == TYPE_PREAMBULE
    assert blocs[0].texte.startswith("texte seul")


# ------------------------------------------------- texte original preserve

def test_texte_original_preserve_accents_et_euro():
    """On cherche en canonique mais on rend l'original : accents et € intacts."""
    texte = (
        "Article 4 - Capital social\n"
        "La Soci\u00e9t\u00e9 est une SAS au capital de 50 000 \u20ac.\n"
    )
    blocs = splitter(fabrication(texte, [("Article 4 - Capital social", 0)]))
    rendu = blocs[-1].texte
    assert "Soci\u00e9t\u00e9" in rendu, rendu
    assert "50 000 \u20ac" in rendu, rendu
    assert rendu.strip().endswith("\u20ac."), repr(rendu)  # ponctuation finale conservee


def test_les_coupes_n_ignorent_les_accents():
    """Une coupe ne doit pas separer la lettre de son diacritique."""
    texte = "Article 1 - Forme\nSoci\u00e9t\u00e9\n"
    blocs = splitter(fabrication(texte, [("Article 1 - Forme", 0)]))
    # l'ancre est en position 0 : pas de preambule, le bloc EST le premier
    assert len(blocs) == 1
    rendu = blocs[0].texte
    assert rendu.rstrip().endswith("Soci\u00e9t\u00e9"), repr(rendu)
    assert not unicodedata.category(rendu.rstrip()[-1]) == "Mn"


def test_bloc_sans_accent_reste_trouvable():
    """Un libelle sans accent retrouve un texte avec accent, et l'inverse."""
    texte = "Article 3 - D\u00e9nomination sociale\nLa d\u00e9nomination est « Wink ».\n"
    blocs = splitter(fabrication(texte, [("Article 3 - Denomination sociale", 0)]))
    assert blocs[-1].trouve_dans_pdf
    assert "La d\u00e9nomination est" in blocs[-1].texte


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
