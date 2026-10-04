"""Tests du controle C-03 et du pont des valeurs. Aucun acces base.

Lancer : python agents/document_audit_agent/tests/test_coherence_capital.py

Le contexte est fabrique a la main : c'est tout l'interet de la separation
`ContexteAudit` / backend. Un controle se teste donc sans base, sans PDF et
sans appel LLM -- et les cas qui ont produit 22 faux positifs sur le coffre-fort
sont la.

Le cas le plus important est le dernier : un bloc d'apports contient le capital,
les apports de chaque associe, le surplus et la valeur nominale. Comparer
chacun de ces montants au capital produit du bruit, pas une anomalie.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent.contexte_audit import (  # noqa: E402
    BlocAudite,
    ContexteAudit,
    ProfilEntrepreneur,
)
from agents.document_audit_agent.tools import coherence_capital as c03  # noqa: E402
from agents.document_audit_agent.valeurs_document import ValeurFigee  # noqa: E402
from agents.shared.document_processing.document_instance.instance import (  # noqa: E402
    InstanceDocument,
)


@dataclass
class InstanceFactice:
    """Le strict minimum pour que le contexte se laisse construire. Les tests ne
    touchent pas l'instance : ils prouvent que l'audit marche a partir du seul
    contexte."""

    document_version_id: str = "v1"
    document_type: str = "statuts"
    version_number: int | None = 1
    blocs: list = None

    def couverture(self) -> dict:
        return {"blocs": len(self.blocs or [])}


def bloc(texte: str, code_section: str | None, valeurs: list[tuple] | None = None,
         titre: str = "", ordre: int = 0) -> BlocAudite:
    return BlocAudite(
        ordre=ordre,
        libelle=titre or (code_section or ""),
        type_bloc="article",
        titre=titre or (code_section or "bloc"),
        texte=texte,
        page_debut=1,
        code_section=code_section,
        code_clause=None,
        article_reference=None,
        numero_affiche=None,
        valeurs=[
            ValeurFigee(code_section=code_section, nom_variable=n, valeur=v)
            for n, v in (valeurs or [])
        ],
    )


def contexte(blocs, capital=Decimal("20000.00"), document_type="statuts") -> ContexteAudit:
    return ContexteAudit(
        document_version_id="v1",
        document_type=document_type,
        version_number=1,
        instance=InstanceFactice(document_type=document_type, blocs=blocs),
        blocs=blocs,
        profil=ProfilEntrepreneur(capital_social=capital),
    )


# ------------------------------------------------------------------ sans anomalie

def test_un_capital_concordant_ne_produit_rien():
    blocs = [
        bloc(
            "Article 7 - Capital social\nLe capital est fixé à 20000.00 euros.",
            "titre_article_7",
            [("capital_social", "20000.00")],
            ordre=1,
        )
    ]
    assert c03.executer(contexte(blocs)) == []


def test_la_typographie_du_document_ne_compte_pas():
    """`20 000`, `20000.00` et `20\xa0000` sont le meme nombre. Le test le
    verifie dans les trois ecritures reelles du coffre-fort."""
    for figee in ("20 000", "20000.00", "20\xa0000", "20000"):
        blocs = [
            bloc(
                "Le capital est fixé à 20000.00 euros.",
                "titre_article_7",
                [("capital_social", figee)],
                ordre=1,
            )
        ]
        assert c03.executer(contexte(blocs)) == [], figee


# ------------------------------------------------- 1. le profil a bouge

def test_un_profil_modifie_apres_la_generation_est_signale():
    blocs = [
        bloc(
            "Le capital est fixé à 20000.00 euros.",
            "titre_article_7",
            [("capital_social", "20000.00")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(contexte(blocs, capital=Decimal("25000.00")))
    assert len(anomalies) == 1
    a = anomalies[0]
    assert a.code == "capital_divergent"
    assert a.cible == "titre_article_7", "l'anomalie doit etre cliquable"
    assert a.est_ouvrable
    assert a.gravite == "important"
    assert a.source == "code" and a.confiance == "haute"
    assert not a.incoherences(), a.incoherences()
    # et le message doit contenir les deux nombres : sans quoi l'utilisateur
    # ne peut pas verifier
    assert "20" in a.message and "25" in a.message, a.message


def test_un_ecart_d_infime_nest_pas_une_anomalie():
    """Un centime d'ecart vient de l'arrondi de lecture, pas d'un changement."""
    blocs = [
        bloc("capital 20000.00 euros", "titre_article_7",
             [("capital_social", "20000.00")], ordre=1)
    ]
    assert c03.executer(contexte(blocs, capital=Decimal("20000.01"))) == []


# ------------------------------------ 2. le capital est-il dit dans le texte ?

def test_un_capital_fige_absent_du_texte_est_signale():
    """Coherence INTERNE : ce que le generateur a enregistre et ce qu'il a
    imprime doivent dire la meme chose."""
    blocs = [
        bloc(
            "Le capital est fixé à 17500.00 euros.",
            "titre_article_7",
            [("capital_social", "20000.00")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(contexte(blocs))
    codes = [a.code for a in anomalies]
    assert "capital_non_imprime" in codes, codes
    a = next(x for x in anomalies if x.code == "capital_non_imprime")
    assert a.cible == "titre_article_7"


def test_un_bloc_d_apports_ne_produit_pas_une_anomalie_par_montant():
    """LE faux positif que le coffre-fort a produit 22 fois.

    Un bloc d'apports contient le capital, l'apport de chaque associe, le
    surplus et la valeur nominale. Comparer chacun de ces montants au capital
    ne peut donner que du bruit -- c'est une question EXISTENTIELLE
    (« le capital est-il dit quelque part ? »), pas une question d'egalite.
    """
    blocs = [
        bloc(
            "Article 6 - Apports\n"
            "6.1. Apports en numéraire\n"
            "Le capital est fixé à 20000.00 euros.\n"
            "Ahmed ali apporte une somme totale de 14000.0000 euros.\n"
            "ghaya ammari apporte une somme totale de 6000.0000 euros.\n"
            "Le surplus de 1200.0000 euros est inscrit en compte courant.\n"
            "3 actions de 5000.00 euros de valeur nominale chacune.\n"
            "Le montant de 0.00 euros reste dû.\n",
            "titre_article_6",
            [("total_capital", "20000.00")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(contexte(blocs))
    assert anomalies == [], [a.message for a in anomalies]


def test_aucun_montant_lisible_ne_donne_un_report_de_verification_impossible():
    blocs = [
        bloc(
            "Le capital est fixé selon les statuts.",
            "titre_article_7",
            [("capital_social", "20000.00")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(contexte(blocs))
    codes = [a.code for a in anomalies]
    assert "capital_verification_impossible" in codes, codes
    a = next(x for x in anomalies if x.code == "capital_verification_impossible")
    assert a.incertitude, "l'absence de verification doit etre expliquee"


# ------------------------------------------------- 3. le capital n'a jamais ete saisi

def test_un_placeholder_est_un_capital_jamais_renseigne_et_non_illisible():
    """Ce que le coffre-fort a reellement produit. `illisible` aurait ete un
    contresens : la valeur n'est pas illisible, elle n'a jamais ete saisie."""
    blocs = [
        bloc(
            "Article 6 - Apports\nTotal : (capital social non renseigné)",
            "titre_article_6",
            [("total_capital", "(capital social non renseigné)")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(contexte(blocs))
    codes = [a.code for a in anomalies]
    assert codes == ["capital_non_renseigne"], codes
    a = anomalies[0]
    assert a.gravite == "bloquant", "un capital absent bloque le depot"
    assert a.est_ouvrable
    assert not a.incoherences(), a.incoherences()


def test_une_valeur_non_numerique_hors_placeholder_reste_illisible():
    blocs = [
        bloc("texte", "titre_article_7", [("capital_social", "à déterminer")], ordre=1)
    ]
    anomalies = c03.executer(contexte(blocs))
    codes = [a.code for a in anomalies]
    assert codes == ["capital_figee_illisible"], codes
    assert anomalies[0].incertitude, "l'illisibilite doit etre expliquee"


# -------------------------------------------------------- le nom de la variable

def test_le_pacte_nomme_sa_variable_capital_et_non_capital_social():
    """Ecrire un seul des deux noms aurait donne ZERO anomalie sur l'autre
    document -- silencieusement, puisque le controle ne trouve rien et renvoie
    une liste vide, ce qui est indiscernable d'un document conforme."""
    blocs = [
        bloc(
            "Préambule\nSAS au capital de 20000.00 €.",
            "preambule_sans_investisseurs",
            [("capital", "20\xa0000")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(
        contexte(blocs, capital=Decimal("25000.00"), document_type="pacte_fondateurs")
    )
    assert len(anomalies) == 1, [a.code for a in anomalies]
    assert anomalies[0].code == "capital_divergent"


def test_les_variables_par_associe_sont_reconnues():
    """`capital#1` est bien `capital` : le suffixe `#N` distingue la variable de
    chaque associe et ne doit pas la faire manquer.

    Le suffixe existe reellement dans le coffre-fort :
    `nombre_actions#1`, `nombre_actions#2`, `fraction_liberee#1`. Il est ici
    teste sur le pacte, dont la variable du capital est `capital` -- sur les
    statuts elle s'appelle `capital_social` et ne porte pas de suffixe.
    """
    blocs = [
        bloc(
            "Preambule\nSAS au capital de 20000.00 euros.",
            "preambule_sans_investisseurs",
            [("capital#1", "20000.00"), ("nombre_actions#1", "2")],
            ordre=1,
        )
    ]
    anomalies = c03.executer(
        contexte(blocs, capital=Decimal("25000.00"), document_type="pacte_fondateurs")
    )
    assert [a.code for a in anomalies] == ["capital_divergent"], [a.code for a in anomalies]


def test_un_document_sans_capital_renseigne_ne_produit_rien():
    """Pas de variable de capital du tout : le controle n'a rien a dire. Une
    liste vide n'est pas « tout va bien », c'est « rien a verifier » -- et c'est
    le perimetre du rapport qui doit porter cette information."""
    blocs = [bloc("texte", "titre_article_1", [("duree", "10")], ordre=1)]
    assert c03.executer(contexte(blocs)) == []


def test_sans_capital_dans_le_profil_le_document_prime():
    """Un projet sans profil exploitable ne doit pas produire de faux signalement
    : c'est le document qui parle, et il est seul jugeable sur ce point."""
    blocs = [
        bloc("Le capital est fixé à 20000.00 euros.", "titre_article_7",
             [("capital_social", "20000.00")], ordre=1)
    ]
    ctx = contexte(blocs)
    ctx.profil.capital_social = None
    assert c03.executer(ctx) == []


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
