"""Tests de C-02 et de la note de périmètre. Aucun accès base.

Lancer : python agents/document_audit_agent/tests/test_coherence_sections.py

C-02 est le contrôle qui a le plus coûté cher à écrire, parce que sa version
naive — « une section obligatoire sans valeur est vide » — produit un faux
signalement sur les 8 documents pacte. Ces tests gardent la distinction :

- une section qui porte un placeholder → anomalie, et c'est affirmable ;
- une section sans valeur → **indécidable**, et ça va dans le périmètre.

C'est la différence entre « quelque chose ne va pas » et « je n'ai pas su
vérifier ». Les confondre fait perdre à l'utilisateur sa confiance dans tout le
rapport, pas seulement dans le contrôle qui s'est trompé.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent.contexte_audit import (  # noqa: E402
    ContexteAudit,
    ProfilEntrepreneur,
    SectionGabarit,
)
from agents.document_audit_agent.tools import coherence_sections as c02  # noqa: E402
from agents.document_audit_agent.valeurs_document import ValeurFigee  # noqa: E402


@dataclass
class InstanceFactice:
    document_version_id: str = "v1"
    document_type: str = "statuts"
    version_number: int | None = 1
    blocs: list = None

    def couverture(self) -> dict:
        return {"blocs": len(self.blocs or [])}


def contexte(gabarit: dict, presentes: set, valeurs: dict) -> ContexteAudit:
    """Un contexte où le contrôle est entierement pilote par le gabarit — c'est
    sa nature : il ne connait aucun champ, il ne lit que le modèle."""
    return ContexteAudit(
        document_version_id="v1",
        document_type="statuts",
        version_number=1,
        instance=InstanceFactice(blocs=[]),
        blocs=[],
        profil=ProfilEntrepreneur(),
        gabarit=gabarit,
        sections_presentes=presentes,
        valeurs_par_section={
            code: [
                ValeurFigee(code_section=code, nom_variable=n, valeur=v)
                for n, v in lignes
            ]
            for code, lignes in valeurs.items()
        },
    )


def section(code, comportement="mention_obligatoire", obligatoire=True, titre=None):
    return SectionGabarit(
        code_section=code,
        comportement=comportement,
        obligatoire=obligatoire,
        titre=titre or code,
        article=code.split("_")[0],
    )


def codes(anomalies) -> list[str]:
    return [a.code for a in anomalies]


# ------------------------------------------------------------------ l'anomalie

def test_une_section_qui_ne_porte_que_des_placeholders_est_bloquante():
    ctx = contexte(
        {"duree": section("duree")},
        {"duree"},
        {"duree": [("duree_societe", "(durée de la Société non renseignée)")]},
    )
    anomalies = c02.executer(ctx)
    assert codes(anomalies) == ["section_placeholder"], codes(anomalies)
    a = anomalies[0]
    assert a.gravite == "bloquant"
    assert a.cible == "duree" and a.est_ouvrable
    assert not a.incoherences(), a.incoherences()


def test_une_section_partiellement_remplie_est_signalee_comme_telle():
    """Le cas le plus fréquent : des valeurs réelles ET des placeholders.
    Dire « section vide » serait faux — elle ne l'est pas."""
    ctx = contexte(
        {"capital_actions_ordinaires": section("capital_actions_ordinaires")},
        {"capital_actions_ordinaires"},
        {
            "capital_actions_ordinaires": [
                ("nombre_actions", "4"),
                ("valeur_nominale", "5 000"),
                ("capital_social", "(montant du capital social non renseigné)"),
            ]
        },
    )
    anomalies = c02.executer(ctx)
    assert codes(anomalies) == ["section_partiellement_renseignee"], codes(anomalies)
    a = anomalies[0]
    assert a.gravite == "important"
    assert "capital_social" in a.notes[0], a.notes
    assert "2" in a.message, a.message


def test_une_section_renseignee_ne_produit_rien():
    ctx = contexte(
        {"siege_social": section("siege_social")},
        {"siege_social"},
        {"siege_social": [("siege_social", "12 mhamdia, Ben arous")]},
    )
    assert c02.executer(ctx) == []


# ------------------------------------------------------------- les deux filtres

def test_une_section_obligatoire_hors_document_n_est_pas_signalee():
    """L'entrepreneur a decoche l'article : le gabarit n'a pas change, le
    document si. Signaler l'article retire serait du bruit de fond."""
    ctx = contexte(
        {"avantages_particuliers": section("avantages_particuliers")},
        set(),  # rien d'imprime
        {},
    )
    assert c02.executer(ctx) == []


def test_un_texte_statique_n_est_jamais_verse_au_marteau():
    """Mesure : 40 sections obligatoires sont du texte fige. Du texte fige n'a
    rien a produire, et le demander produirait 40 faux signalements d'un coup."""
    ctx = contexte(
        {"article_1": section("article_1", comportement="texte_statique")},
        {"article_1"},
        {},
    )
    assert c02.executer(ctx) == []


def test_une_clause_optionnelle_n_est_jamais_signalee():
    ctx = contexte(
        {"exclusion": section("exclusion", comportement="clause_optionnelle", obligatoire=False)},
        {"exclusion"},
        {},
    )
    assert c02.executer(ctx) == []


def test_une_section_obligatoire_avec_sa_valeur_est_verifiee():
    """Un `variante_obligatoire` et un `donnee_projet` portent aussi des donnees."""
    for comportement in ("variante_obligatoire", "donnee_projet"):
        ctx = contexte(
            {"x": section("x", comportement=comportement)},
            {"x"},
            {"x": [("v", "(valeur non renseignée)")]},
        )
        assert codes(c02.executer(ctx)) == ["section_placeholder"], comportement


# ------------------------------------------ ce qu'on ne peut PAS affirmer

def test_une_section_sans_valeur_enregistree_ne_produit_pas_d_anomalie():
    """LE test le plus important du fichier.

    Une `mention_obligatoire` comme « 10.4 Adhésion au pacte » a un
    `texte_statique` VIDE : son texte vient du code du générateur, pas d'une
    variable. Et le découpage s'arrête aux ancres, donc on ne peut pas
    attribuer de texte à cette section.

    Conclure « section vide » affirmait un fait faux, sur les 8 documents
    pacte. Ne rien dire et le dire dans le périmètre est la seule réponse
    honnête.
    """
    ctx = contexte(
        {"adhesion_engagement_contractuel": section("adhesion_engagement_contractuel")},
        {"adhesion_engagement_contractuel"},
        {},
    )
    assert c02.executer(ctx) == [], "indécidable ne doit pas produire d'anomalie"


def test_la_note_de_perimetre_dit_ce_qui_n_a_pas_pu_etre_verifie():
    ctx = contexte(
        {
            "adhesion_engagement_contractuel": section(
                "adhesion_engagement_contractuel", titre="10.4 Adhésion au pacte"
            ),
            "confidentialite": section("confidentialite", titre="10.1 Confidentialité"),
            "siege_social": section("siege_social"),
        },
        {"adhesion_engagement_contractuel", "confidentialite", "siege_social"},
        {"siege_social": [("siege_social", "12 mhamdia")]},
    )
    note = c02.note_perimetre(ctx)
    assert note is not None
    assert "2 section(s)" in note, note
    assert "10.4 Adhésion au pacte" in note, note
    assert "pas pu être vérifiées" in note, note
    # la section verifiee ne doit pas etre comptee
    assert "siege" not in note.lower(), note


def test_la_note_de_perimetre_est_absente_si_tout_a_ete_verifie():
    ctx = contexte(
        {"siege_social": section("siege_social")},
        {"siege_social"},
        {"siege_social": [("siege_social", "12 mhamdia")]},
    )
    assert c02.note_perimetre(ctx) is None


def test_un_document_avec_aucune_section_a_verifier_ne_produit_rien():
    ctx = contexte({}, set(), {})
    assert c02.executer(ctx) == []


# ----------------------------------------------------- le runner le relaie

def test_le_runner_range_la_note_de_c02_dans_le_perimetre():
    """Sans cela, l'information serait ecrite puis perdue : le contrôle la
    produit, et personne ne la lirait."""
    from agents.document_audit_agent import document_audit_agent as runner

    rapport = runner.auditer(
        contexte(
            {"adhesion_engagement_contractuel": section(
                "adhesion_engagement_contractuel", titre="10.4 Adhésion au pacte"
            )},
            {"adhesion_engagement_contractuel"},
            {},
        )
    )
    entree = next(
        p for p in rapport.perimetre if p.code_controle == c02.CODE_CONTROLE
    )
    assert entree.detail, "la note n'a pas ete rangee dans le perimetre"
    assert "10.4 Adhésion au pacte" in entree.detail
    # et l'audit reste termine : une incertitude n'est pas un echec
    assert rapport.statut == "termine"
    assert rapport.compteurs()["total"] == 0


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
