"""Tests de l'adaptateur et des contrôles qui réutilisent les outils de validation.

Lancer : python agents/document_audit_agent/tests/test_adaptateur.py

Cet adaptateur est le point le plus délicat de la phase 2, parce qu'il fait
tourner du code écrit pour un autre contexte. Trois choses doivent rester
vraies, et chacune a ses tests :

1. **il dérive de l'instantané figé, jamais de la session** — c'est la seule
   raison pour laquelle il fonctionne ;
2. **il ne modifie aucun des sept outils** — ils restent ce qu'ils sont en
   production, sinon on casse la validation à chaque évolution de l'audit ;
3. **il dit ce qu'il ne sait pas faire** — deux des sept vérifications ne sont
   pas reproductibles après génération, et le périmètre doit le dire.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent.adaptateur_validation import (  # noqa: E402
    MESSAGES_ADAPTES,
    depuis_probleme,
    vers_contexte_validation,
)
from agents.document_audit_agent.contexte_audit import (  # noqa: E402
    BlocAudite,
    ContexteAudit,
    ProfilEntrepreneur,
)
from agents.document_audit_agent.tools import coherence_criteres as c08  # noqa: E402
from agents.document_audit_agent.tools import coherence_valeurs as c07  # noqa: E402
from agents.document_audit_agent.valeurs_document import ValeurFigee  # noqa: E402
from agents.document_generation_validation.probleme import (  # noqa: E402
    CIBLE_PAGE,
    CIBLE_SECTION,
    GRAVITE_AVERTISSEMENT,
    GRAVITE_BLOQUANT,
    Probleme,
)


@dataclass
class InstanceFactice:
    document_version_id: str = "v1"
    document_type: str = "statuts"
    version_number: int | None = 1
    blocs: list = None

    def couverture(self) -> dict:
        return {"blocs": len(self.blocs or [])}


def bloc(texte="texte", code_section="titre_article_6", article="6", titre="Article 6",
         page_debut=1) -> BlocAudite:
    return BlocAudite(
        ordre=0, libelle=titre, type_bloc="article", titre=titre, texte=texte,
        page_debut=page_debut, code_section=code_section, code_clause=None,
        article_reference=article, numero_affiche=None, valeurs=[],
    )


def contexte(blocs=None, presentes=None, valeurs=None, clauses=None,
              document_type="statuts", **profil) -> ContexteAudit:
    blocs = blocs if blocs is not None else [bloc()]
    return ContexteAudit(
        document_version_id="v1",
        document_type=document_type,
        version_number=1,
        instance=InstanceFactice(document_type=document_type, blocs=blocs),
        blocs=blocs,
        profil=ProfilEntrepreneur(**profil),
        sections_presentes=presentes if presentes is not None else set(),
        valeurs_par_section={
            code: [
                ValeurFigee(
                    code_section=code,
                    nom_variable=n,
                    valeur=v,
                    code_clause=clause,
                    saisie_manuellement=manuel,
                )
                for n, v, clause, manuel in lignes
            ]
            for code, lignes in (valeurs or {}).items()
        },
        clauses=clauses or {},
    )


# ------------------------------------------------ l'adaptateur lit la source juste

def test_les_valeurs_figees_deviennent_les_valeurs_de_la_reponse():
    """C'est TOUT l'adaptateur : la réponse de session est reconstituée depuis
    l'instantané figé. Mêmes noms de variables, mêmes valeurs."""
    ctx = contexte(
        presentes={"apports"},
        valeurs={"apports": [("somme#1", "5000", None, True)]},
    )
    cv = vers_contexte_validation(ctx)
    assert len(cv.sections) == 1
    assert cv.sections[0].reponse["valeurs"] == {"somme#1": "5000"}
    assert cv.sections[0].reponse["inclus"] is True
    assert cv.sections[0].saisie_utilisateur is True


def test_le_code_clause_et_la_saisie_viennent_de_l_instantane():
    ctx = contexte(
        presentes={"cession"},
        valeurs={"cession": [("seuil", "30", "cession_libre_gex", False)]},
    )
    cv = vers_contexte_validation(ctx)
    section = cv.sections[0]
    assert section.reponse["code_clause"] == "cession_libre_gex"
    assert section.saisie_utilisateur is False, "une valeur deduite n'est pas saisie"


def test_une_section_sans_valeur_figee_n_est_pas_passee():
    """On sait que son ARTICLE est imprime, pas que la section elle-meme l'est :
    son texte vient du generateur. La passer a `correction_renvois` lui ferait
    proposer une correction pour une clause absente du document."""
    ctx = contexte(presentes={"confidentialite", "siege_social"}, valeurs={})
    cv = vers_contexte_validation(ctx)
    assert cv.sections == []


def test_une_section_hors_document_n_est_pas_passee():
    ctx = contexte(
        presentes=set(),
        valeurs={"exclusion": [("seuil", "30", None, True)]},
    )
    assert vers_contexte_validation(ctx).sections == []


def test_les_blocs_ont_leur_texte_imprime():
    """`filet_placeholders` ne lit que ca. C'est la seule chose dont il a besoin,
    et c'est exactement ce que l'utilisateur voit en ouvrant son PDF."""
    blocs = [bloc(texte="Le president est (date de naissance non renseignée)")]
    cv = vers_contexte_validation(contexte(blocs=blocs))
    assert cv.blocs[0].texte.startswith("Le president est")
    assert cv.blocs[0].code_section == "titre_article_6"


def test_les_numeros_d_articles_vennent_des_blocs():
    blocs = [bloc(article="6"), bloc(article="7", code_section="titre_article_7")]
    cv = vers_contexte_validation(contexte(blocs=blocs))
    assert cv.articles_presents == {"6", "7"}


def test_un_document_sans_numerotation_donne_none_et_non_un_ensemble_vide():
    """`correction_renvois` teste `is None`. Un ensemble vide ferait croire que
    le document n'a aucun article — et lui ferait corriger tous les renvois."""
    cv = vers_contexte_validation(contexte(blocs=[bloc(article=None)]))
    assert cv.articles_presents is None


def test_le_profil_alimente_les_associes_et_les_dirigeants():
    ctx = contexte(
        capital_social=Decimal("20000.00"),
        associes=[("ghaya ammari", Decimal("70.00"), "numeraire", True)],
        dirigeants=[("Président", "Ahmed ali", "12 ans")],
    )
    cv = vers_contexte_validation(ctx)
    assert cv.capital_social == Decimal("20000.00")
    assert cv.associes[0].nom == "ghaya ammari"
    assert cv.associes[0].pourcentage_capital == Decimal("70.00")
    assert cv.dirigeants[0].role == "Président"
    # et la methode de contexte derivee fonctionne
    assert cv.premier_dirigeant("Président").nom == "Ahmed ali"
    assert cv.montant_apport(cv.associes[0]) == Decimal("14000.00")


def test_les_corrections_de_texte_sont_jetees():
    """L'audit ne corrige rien : un document depose ne se corrige pas. La liste
    est creee vide a chaque conversion, donc ce que `correction_renvois` y
    ecrit disparait."""
    ctx = contexte(
        presentes={"apports"},
        valeurs={"apports": [("somme#1", "1", None, True)]},
    )
    cv = vers_contexte_validation(ctx)
    cv.corrections_texte.append({"code_section": "apports", "remplace": "X", "par": "Y"})
    frais = vers_contexte_validation(ctx)
    assert frais.corrections_texte == []


# ---------------------------------------------------------- la conversion retour

def test_un_probleme_bloquant_devient_une_anomalie_bloquante():
    anomalie = depuis_probleme(
        Probleme(
            code="chronologie_premier_exercice",
            message_court="Clôture avant signature",
            message="Le premier exercice se termine avant la signature.",
            gravite=GRAVITE_BLOQUANT,
            cible_type=CIBLE_SECTION,
            cible="exercice_social",
            cible_libelle="Article 30 - Exercice social",
            base_legale="Art. L. 123-9",
        ),
        "C-07",
        famille="INT",
    )
    assert anomalie.gravite == "bloquant"
    assert anomalie.code_controle == "C-07"
    assert anomalie.cible == "exercice_social"
    assert anomalie.cible_libelle == "Article 30 - Exercice social"
    assert anomalie.cible_type == "valeur"
    assert "Art. L. 123-9" in anomalie.notes[0]
    assert not anomalie.incoherences(), anomalie.incoherences()


def test_un_avertissement_devient_important_et_pas_mineur():
    """« avertissement » et « mineur » ne sont pas le meme mot chez nous, et le
    mapping doit etre explicite plutot que laisse au tri alphabétique."""
    anomalie = depuis_probleme(
        Probleme(
            code="x", message_court="c", message="m",
            gravite=GRAVITE_AVERTISSEMENT, cible_type=CIBLE_PAGE,
        ),
        "C-07",
        famille="INT",
    )
    assert anomalie.gravite == "important"
    assert anomalie.cible_type == "document"


# ------------------------------------------------ le message au temps de l'audit

def test_un_message_ecrit_au_futur_est_reecrit_au_present():
    """Les outils écrivent pour un document qui n'existe pas encore. Dans un
    audit il existe, et il imprime DÉJÀ ce texte : seul le temps du verbe
    était faux, et c'est tout ce que l'adaptateur touche."""
    probleme = Probleme(
        code="document_texte_manquant",
        message_court="Information manquante : Date de naissance",
        message=(
            "Sans cette information, les statuts afficheraient « "
            "(date de naissance non renseignée) » à cet endroit."
        ),
        champ="Date de naissance",
    )
    anomalie = depuis_probleme(probleme, "C-08", famille="INT")
    assert "afficheraient" not in anomalie.message
    assert "Le document imprime" in anomalie.message
    assert "(date de naissance non renseignée)" in anomalie.message
    assert anomalie.message_court == "Information manquante : Date de naissance"


def test_le_message_reecrit_n_a_pas_d_espaces_en_trop():
    anomalie = depuis_probleme(
        Probleme(
            code="document_texte_manquant",
            message_court="Information manquante : Capital",
            message="Sans cette information, les statuts afficheraient «  (capital non renseigné)  ».",
            champ="Capital",
        ),
        "C-08",
        famille="INT",
    )
    assert "«  (" not in anomalie.message
    assert "»  :" not in anomalie.message


def test_un_message_inconnu_est_laisse_tel_quel():
    """Mieux vaut un message imparfait qu'un message invente."""
    anomalie = depuis_probleme(
        Probleme(code="inconnu", message_court="c", message="m", gravite=GRAVITE_BLOQUANT),
        "C-07",
        famille="INT",
    )
    assert anomalie.message == "m" and anomalie.message_court == "c"
    assert "inconnu" not in MESSAGES_ADAPTES


def test_un_format_de_message_change_ne_provoque_pas_d_invention():
    probleme = Probleme(
        code="document_texte_manquant",
        message_court="Information manquante : Capital",
        message="Le texte vaudit dire des choses.",
        champ="Capital",
    )
    anomalie = depuis_probleme(probleme, "C-08", famille="INT")
    assert anomalie.message == "Le texte vaudit dire des choses."


# ------------------------------------------- les controles qui reutilisent

def test_c07_reutilise_les_quatre_outils_existants():
    assert len(c07.OUTILS) == 4
    noms = {outil.NOM for outil in c07.OUTILS}
    assert noms == {
        "coherence_apports",
        "chronologie_dates",
        "dirigeants_selon_articles",
        "dispense_commissaire",
    }


def test_c08_reutilise_les_trois_outils_existants():
    assert len(c08.OUTILS) == 3
    noms = {outil.NOM for outil in c08.OUTILS}
    assert noms == {
        "filet_placeholders",
        "correction_renvois",
        "controle_juridique_attente",
    }


def test_c07_ne_dit_rien_sur_un_document_ou_il_ne_porte_sur_rien():
    """Les quatre outils portent sur des variables de statuts. Sur un pacte ils
    ne trouvent rien — et une liste vide y est indiscernable d'un pacte
    conforme. C'est le faux silence que l'agent existe pour eviter."""
    ctx = contexte(document_type="pacte_fondateurs", presentes={"x"},
                   valeurs={"x": [("v", "1", None, True)]})
    note = c07.note_perimetre(ctx)
    assert note is not None
    assert "statuts" in note


def test_c07_ne_reserve_rien_sur_un_document_de_statuts():
    assert c07.note_perimetre(contexte()) is None


def test_c08_dit_que_le_controle_juridique_est_irrécupérable():
    note = c08.note_perimetre(contexte())
    assert note is not None
    assert "décision de droit" in note, note
    assert "session" in note, note


def test_c08_dit_que_les_renvois_ne_sont_pas_vérifiables_sans_numérotation():
    note = c08.note_perimetre(contexte(blocs=[bloc(article=None)]))
    assert "renvois" in note, note


def test_c08_detecte_un_placeholder_reellement_imprime():
    """Le cas le plus direct : ce que l'utilisateur voit en ouvrant son PDF."""
    blocs = [bloc(texte="Signé par (date de naissance non renseignée) le 01/01/2026")]
    ctx = contexte(blocs=blocs, presentes={"cloture"},
                   valeurs={"cloture": [("date_signature", "01/01/2026", None, True)]})
    anomalies = c08.executer(ctx)
    codes = [a.code for a in anomalies]
    assert "document_texte_manquant" in codes, codes
    anomalie = next(a for a in anomalies if a.code == "document_texte_manquant")
    assert anomalie.code_controle == "C-08"
    assert "Le document imprime" in anomalie.message


def test_c08_ne_signale_pas_un_document_sans_trou():
    blocs = [bloc(texte="Les statuts sont signés le 01/01/2026")]
    ctx = contexte(blocs=blocs, presentes={"cloture"},
                   valeurs={"cloture": [("date_signature", "01/01/2026", None, True)]})
    assert [a for a in c08.executer(ctx) if a.code == "document_texte_manquant"] == []


def test_un_outil_qui_leve_ne_fait_pas_tomber_le_controle():
    """Les trois autres sont exacts : les perdre serait pire que l'erreur."""
    from types import SimpleNamespace

    def casse(contexte_validation, precedents=None):
        raise RuntimeError("boum")

    def bon(contexte_validation, precedents=None):
        return []

    def en_panne():
        return SimpleNamespace(
            CODE_CONTROLE="C-08", LIBELLE="l", NOM="cassee", executer=casse
        )

    def en_tete():
        return SimpleNamespace(
            CODE_CONTROLE="C-08", LIBELLE="l", NOM="saine", executer=bon
        )

    original = c08.OUTILS
    c08.OUTILS = (en_panne(), en_tete())
    try:
        anomalies = c08.executer(contexte())
    finally:
        c08.OUTILS = original
    codes = [a.code for a in anomalies]
    assert "outil_cassee_indisponible" in codes, codes
    assert "outil_saine_indisponible" not in codes
    a = next(x for x in anomalies if x.code == "outil_cassee_indisponible")
    assert a.incertitude, "une verification non faite doit etre expliquee"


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
