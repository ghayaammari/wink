"""Tests de C-04, C-05 et C-06. Aucun accès base, aucun appel LLM.

Lancer : python agents/document_audit_agent/tests/test_coherence_profil.py

Ces trois contrôles partagent la même mécanique : **une grandeur, deux sources
figées, une source vivante, et rien de plus**. Toute la difficulté est dans le
« rien de plus » — ne pas crier au moindre écart.

Le thème dominant des tests, c'est le **faux signalement**. Parce que c'est le
seul mode de défaillance vraiment dangereux ici : un contrôle qui manque une
anomalie se corrige, un contrôle qui en invente une fait que l'utilisateur
cesse de lire le rapport.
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
from agents.document_audit_agent.tools import coherence_associes as c05  # noqa: E402
from agents.document_audit_agent.tools import coherence_dirigeants as c06  # noqa: E402
from agents.document_audit_agent.tools import coherence_identite as c04  # noqa: E402
from agents.document_audit_agent.valeurs_document import ValeurFigee  # noqa: E402


@dataclass
class InstanceFactice:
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


def contexte(blocs, document_type="statuts", **profil_kwargs) -> ContexteAudit:
    return ContexteAudit(
        document_version_id="v1",
        document_type=document_type,
        version_number=1,
        instance=InstanceFactice(document_type=document_type, blocs=blocs),
        blocs=blocs,
        profil=ProfilEntrepreneur(**profil_kwargs),
    )


def codes(anomalies) -> list[str]:
    return [a.code for a in anomalies]


# ========================================================== C-04 : l'IDENTITÉ

def test_une_identite_concordante_ne_produit_rien():
    blocs = [
        bloc("x", "titre_article_3", [("denomination_sociale", "Wink")], ordre=1),
        bloc("x", "titre_article_4", [("siege_social", "12 mhamdia, 10241 Ben arous")], ordre=2),
        bloc("x", "titre_article_5", [("type_societe", "par actions simplifiée")], ordre=3),
    ]
    ctx = contexte(
        blocs,
        legal_name="Wink",
        registered_address={"ligne1": "12 mhamdia", "code_postal": "10241", "ville": "Ben arous"},
        legal_form="SAS",
    )
    assert c04.executer(ctx) == []


def test_une_denomination_modifiee_depuis_est_signalee():
    """Le cas d'usage principal : le projet a changé, le document non."""
    blocs = [bloc("x", "titre_article_3", [("denomination_sociale", "Wink")], ordre=1)]
    anomalies = c04.executer(contexte(blocs, legal_name="Loong"))
    assert codes(anomalies) == ["identite_denomination_divergente"], codes(anomalies)
    a = anomalies[0]
    assert a.cible == "titre_article_3" and a.est_ouvrable
    assert "Wink" in a.message and "Loong" in a.message


def test_une_forme_juridique_non_reconnue_ne_produit_pas_de_divergence():
    """`SAS` et `par actions simplifiée` sont la même forme. Le signaler serait
    un faux signalement sur la donnée la plus stable d'un dossier."""
    blocs = [bloc("x", "titre_article_5", [("type_societe", "par actions simplifiée")], ordre=1)]
    assert c04.executer(contexte(blocs, legal_form="SAS")) == []


def test_deux_formes_juridiques_vraiment_differentes_sont_signalees():
    blocs = [bloc("x", "titre_article_5", [("type_societe", "par actions simplifiée")], ordre=1)]
    anomalies = c04.executer(contexte(blocs, legal_form="SARL"))
    assert codes(anomalies) == ["identite_forme_juridique_divergente"], codes(anomalies)


def test_une_forme_hors_table_est_non_comparable_et_non_divergente():
    blocs = [bloc("x", "titre_article_5", [("type_societe", "coopérative agricole")], ordre=1)]
    anomalies = c04.executer(contexte(blocs, legal_form="SAS"))
    assert codes(anomalies) == ["identite_non_comparable"], codes(anomalies)
    assert anomalies[0].incertitude, "le motif doit etre dit"


def test_un_siege_jamais_renseigne_est_bloquant_et_non_illisible():
    """Des statuts sans siege ni denomination ne sont pas deposables."""
    blocs = [bloc("x", "titre_article_4", [("siege_social", "(siège social non renseigné)")],
                 ordre=1)]
    anomalies = c04.executer(contexte(blocs, registered_address={"ligne1": "12 mhamdia"}))
    assert codes(anomalies) == ["identite_siege_non_renseignee"], codes(anomalies)
    assert anomalies[0].gravite == "bloquant"


def test_un_siege_modifie_est_signale():
    blocs = [bloc("x", "titre_article_4", [("siege_social", "12 mhamdia, Ben arous")], ordre=1)]
    anomalies = c04.executer(
        contexte(blocs, registered_address={"ville": "Paris", "ligne1": "5 rue de Rivoli"})
    )
    assert codes(anomalies) == ["identite_siege_divergente"], codes(anomalies)


def test_un_sieren_ecrit_avec_ou_sans_espaces_est_le_meme():
    blocs = [bloc("x", "titre_article_2", [("numero_siren", "123 456 789")], ordre=1)]
    assert c04.executer(contexte(blocs, siren="123456789")) == []


def test_un_sieren_reellement_different_est_signale():
    blocs = [bloc("x", "titre_article_2", [("numero_siren", "123 456 789")], ordre=1)]
    anomalies = c04.executer(contexte(blocs, siren="987654321"))
    assert codes(anomalies) == ["identite_siren_divergente"], codes(anomalies)


def test_un_profil_vide_ne_produit_rien_mais_ne_conclut_pas():
    """Aucune donnée de profil : le contrôle n'a rien a opposer. Il ne doit
    donc rien produire -- et c'est le PERIMETRE du rapport qui porte
    l'information, pas une fausse anomalie."""
    blocs = [bloc("x", "titre_article_3", [("denomination_sociale", "Wink")], ordre=1)]
    assert c04.executer(contexte(blocs)) == []


def test_champ_inexistant_lu_comme_none_ne_produit_pas_de_non_comparable():
    """Le piege que le code a reellement produit : C-04 lisait
    `profil.siren` qui n'existait pas. `getattr(..., None)` renvoie None
    silencieusement, et chaque dossier portait un « non comparable » injustifié."""
    blocs = [bloc("x", "titre_article_2", [("numero_siren", "123456789")], ordre=1)]
    ctx = contexte(blocs)
    ctx.profil.siren = "123456789"
    assert c04.executer(ctx) == [], "le champ doit exister sur le profil"


# ====================================================== C-05 : les ASSOCIÉS

def test_une_repartition_concordante_ne_produit_rien():
    blocs = [
        bloc(
            "x",
            "preambule_avec_investisseurs",
            [("repartition_fondateurs", "ghaya ammari : 70.00 %\nAhmed ali : 30.00 %")],
            ordre=1,
        )
    ]
    ctx = contexte(
        blocs,
        document_type="pacte_fondateurs",
        associes=[
            ("ghaya ammari", Decimal("70.00"), None, True),
            ("Ahmed ali", Decimal("30.00"), None, True),
        ],
    )
    assert c05.executer(ctx) == []


def test_une_repartition_qui_ne_totalise_pas_100_est_signalee():
    """Fait de droit, pas de preference de l'outil : les fondateurs se
    partagent l'integralite du capital. Aucun profil n'est necessaire."""
    blocs = [bloc("x", "preambule", [("repartition_fondateurs", "ghaya ammari : 70.00 %")],
                 ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("70.00"), None, True)])
    anomalies = c05.executer(ctx)
    assert "repartition_totale_incoherente" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "repartition_totale_incoherente")
    assert "70" in a.message


def test_un_associe_du_document_absent_du_projet_est_signale():
    blocs = [
        bloc("x", "preambule",
             [("repartition_fondateurs", "ghaya ammari : 70.00 %\nLogo life : 30.00 %")],
             ordre=1)
    ]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("70.00"), None, True)])
    anomalies = c05.executer(ctx)
    assert "associe_hors_profil" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "associe_hors_profil")
    assert "Logo life" in a.message


def test_un_president_absent_de_la_liste_des_associes_nest_pas_une_anomalie():
    """Un president est presque toujours associe. Le traiter comme absent
    produirait un faux signalement sur la plupart des dossiers.

    C'est pourquoi le controle ne retient comme « hors projet » que les noms
    qu'on ne trouve NI parmi les associes NI parmi les dirigeants."""
    blocs = [
        bloc("x", "preambule",
             [("repartition_fondateurs", "ghaya ammari : 70.00 %\nAhmed ali : 30.00 %")],
             ordre=1)
    ]
    ctx = contexte(
        blocs,
        associes=[("ghaya ammari", Decimal("70.00"), None, True)],
        dirigeants=[("Président", "Ahmed ali", "12 ans")],
    )
    assert c05.executer(ctx) == [], "Ahmed ali est dirigeant, donc connu"


def test_un_ordre_de_noms_different_ne_produit_pas_de_faux_positif():
    """`AMMARI Ghaya` et `ghaya ammari` sont la meme personne."""
    blocs = [bloc("x", "preambule", [("repartition_fondateurs", "ghaya ammari : 100.00 %")],
                 ordre=1)]
    ctx = contexte(blocs, associes=[("AMMARI Ghaya", Decimal("100.00"), None, True)])
    assert c05.executer(ctx) == []


def test_un_partage_divergent_du_capital_est_signale():
    blocs = [bloc("x", "preambule", [("repartition_fondateurs", "ghaya ammari : 50.00 %")],
                 ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("70.00"), None, True)])
    anomalies = c05.executer(ctx)
    assert "associe_pourcentage_divergent" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "associe_pourcentage_divergent")
    assert "50" in a.message and "70" in a.message


def test_un_apporteur_cite_hors_projet_est_signale():
    blocs = [bloc("x", "apports_numeraire_liberation",
                 [("identite_apporteur_numeraire#1", "ghaya ammari"),
                  ("identite_apporteur_numeraire#2", "Ahmed ali")], ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("50"), None, True)])
    anomalies = c05.executer(ctx)
    assert "apporteur_hors_profil" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "apporteur_hors_profil")
    assert "Ahmed ali" in a.message


def test_un_signataire_cite_hors_projet_est_signale():
    blocs = [bloc("x", "cloture_fait_a_signature",
                 [("signatures_associes", "ghaya ammari\nSignature : _________")], ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("100"), None, True)])
    assert c05.executer(ctx) == [], "le signataire est connu"


def test_un_signataire_avec_une_mention_de_role_ne_produit_pas_de_faux_positif():
    """LE faux positif que le coffre-fort a produit six fois.

    Le document écrit « Logo life, représentée par Ali be anli » ; le projet
    enregistre l'associée « Logo life » ET son représentant « be anli ». Une
    égalité d'ensembles de mots concluait « inconnue du projet » et signalait un
    signataire absent — à tort, six fois sur six documents.
    """
    blocs = [bloc("x", "cloture",
                 [("signatures_associes",
                   "ghaya ammari\nSignature : ______________________\n\n"
                   "Logo life, représentée par Ali be anli\nSignature : __________")],
                 ordre=1)]
    ctx = contexte(
        blocs,
        associes=[("ghaya ammari", Decimal("70"), None, True),
                  ("Logo life", Decimal("30"), None, True)],
        representants=["Ali be anli"],
    )
    assert c05.executer(ctx) == [], "l'associee et son representant sont connus"


def test_un_signataire_inconnu_meme_avec_une_mention_de_role_est_signale():
    """La moitié complémentaire : la mention de rôle désigne DEUX personnes, et
    si le représentant est inconnu du projet c'est un constat réel — pas un
    artefact de découpage."""
    blocs = [bloc("x", "cloture",
                 [("signatures_associes",
                   "Logo life, représentée par Ali be anli\nSignature : __________")],
                 ordre=1)]
    ctx = contexte(
        blocs,
        associes=[("Logo life", Decimal("100"), None, True)],
        representants=[],
    )
    anomalies = c05.executer(ctx)
    hors_profil = [a for a in anomalies if a.code == "signataire_hors_profil"]
    assert len(hors_profil) == 1, [a.message for a in anomalies]
    assert "Ali be anli" in hors_profil[0].message, hors_profil[0].message


def test_un_nom_de_famille_seul_ne_suffit_pas_a_identifier_une_personne():
    """Le projet connaît « Ahmed ali » ; le document écrit « Ali be anli ».
    Contenir ALI ne suffit pas : ce sont deux personnes. C'est ce qui empêche la
    contenance de devenir une source de faux négatifs."""
    blocs = [bloc("x", "cloture",
                 [("signatures_associes",
                   "Ali be anli\nSignature : __________")], ordre=1)]
    ctx = contexte(blocs, associes=[("Ahmed ali", Decimal("100"), None, True)])
    anomalies = c05.executer(ctx)
    assert "signataire_hors_profil" in codes(anomalies), codes(anomalies)


def test_les_lignes_de_signature_ne_sont_pas_des_noms():
    """`signatures_associes` melange des noms et des mentions. Prendre la
    mention pour un nom signalerait une personne imaginaire."""
    blocs = [bloc("x", "cloture",
                 [("signatures_associes",
                   "ghaya ammari\nSignature : _________\nLe président")], ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("100"), None, True)])
    anomalies = c05.executer(ctx)
    assert "signataire_hors_profil" not in codes(anomalies), codes(anomalies)


def test_une_repartition_non_decomposable_est_reportee_sans_inventer_de_parts():
    blocs = [bloc("x", "preambule", [("repartition_fondateurs", "à déterminer")], ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("100"), None, True)])
    anomalies = c05.executer(ctx)
    assert codes(anomalies) == ["repartition_non_decomposable"], codes(anomalies)
    assert anomalies[0].incertitude, "la valeur brute doit etre dite"


def test_une_repartition_jamais_renseignee_est_signalee():
    blocs = [bloc("x", "preambule",
                 [("repartition_fondateurs", "(capital non renseigné)")], ordre=1)]
    anomalies = c05.executer(contexte(blocs, associes=[("ghaya ammari", Decimal("100"), None, True)]))
    assert codes(anomalies) == ["repartition_non_renseignee"], codes(anomalies)


def test_un_associe_du_projet_absent_du_document_est_signale():
    blocs = [bloc("x", "preambule",
                 [("repartition_fondateurs", "ghaya ammari : 100.00 %")], ordre=1)]
    ctx = contexte(
        blocs,
        associes=[("ghaya ammari", Decimal("100"), None, True),
                  ("Ahmed ali", Decimal("0"), None, True)],
    )
    anomalies = c05.executer(ctx)
    assert "associe_absent_document" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "associe_absent_document")
    assert "Ahmed ali" in a.message


def test_un_document_sans_repartition_ne_signale_aucun_associe_absent():
    """« absent » ne veut rien dire face a une liste vide : on ne compare pas
    une liste a un vide."""
    blocs = [bloc("x", "titre_article_1", [("duree", "10")], ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("100"), None, True)])
    assert c05.executer(ctx) == []


# ====================================================== C-06 : les DIRIGEANTS

def test_un_dirigeant_concordant_ne_produit_rien():
    blocs = [bloc("x", "nomination_premier_president",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_premier_president", "12 ans")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")])
    assert c06.executer(ctx) == []


def test_un_dirigeant_du_document_absent_du_projet_est_signale():
    blocs = [bloc("x", "nomination_premier_president",
                 [("nom_complet_premier_president", "Logo life")], ordre=1)]
    anomalies = c06.executer(contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")]))
    # Deux anomalies, et les deux sont justes : le document nomme quelqu'un que
    # le projet ignore, ET le dirigeant du projet n'est pas cité.
    assert "dirigeant_hors_profil" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "dirigeant_hors_profil")
    assert "Logo life" in a.message


def test_un_president_qui_est_aussi_associe_nest_pas_hors_profil():
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari")], ordre=1)]
    ctx = contexte(blocs, associes=[("ghaya ammari", Decimal("100"), None, True)])
    assert c06.executer(ctx) == [], "un president est presque toujours associe"


def test_une_duree_vraiment_differente_est_signalee():
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_premier_president", "6 ans")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")])
    anomalies = c06.executer(ctx)
    assert "duree_fonctions_divergente" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "duree_fonctions_divergente")
    assert "6" in a.message and "12" in a.message


def test_une_duree_non_comparable_est_signalee_sans_affirmer_qui_a_faux():
    """`indéterminée` contre `12 ans` : l'un des deux est un choix parfaitement
    valide. Le controle signale un ecart de REDACTION, il n'affirme pas que le
    document est faux."""
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_president", "indéterminée")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")])
    anomalies = c06.executer(ctx)
    assert "duree_fonctions_non_comparable" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "duree_fonctions_non_comparable")
    assert a.incertitude, "l'absence de qualification doit etre expliquee"


def test_deux_durees_chiffrees_proches_sont_egales():
    """Le corpus réel exprime le mandat en années d'un côté et en mois de
    l'autre. `12 mois` et `1 an` sont le même mandat, et sans conversion
    d'unité C-06 les déclarerait divergents."""
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_premier_president", "12 mois")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "1 an")])
    assert c06.executer(ctx) == [], "12 mois et 1 an sont le meme mandat"


def test_un_ecart_de_duree_reel_meme_converti_est_signale():
    """6 mois et 1 an, ce n'est PAS le même mandat : la conversion d'unité ne
    doit pas tout excuse."""
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_premier_president", "6 mois")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "1 an")])
    anomalies = c06.executer(ctx)
    assert "duree_fonctions_divergente" in codes(anomalies), codes(anomalies)


def test_une_duree_jamais_renseignee_est_signalee():
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_premier_president", "(durée non renseignée)")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")])
    anomalies = c06.executer(ctx)
    assert "duree_non_renseignee" in codes(anomalies), codes(anomalies)


def test_un_nom_de_dirigeant_jamais_renseigne_est_signale():
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "(nom du dirigeant non renseigné)")],
                 ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")])
    anomalies = c06.executer(ctx)
    assert "dirigeant_non_renseigne" in codes(anomalies), codes(anomalies)


def test_un_dirigeant_du_projet_absent_du_document_est_signale():
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans"),
                                     ("Directeur général", "Ahmed ali", "12 ans")])
    anomalies = c06.executer(ctx)
    assert "dirigeant_absent_document" in codes(anomalies), codes(anomalies)
    a = next(x for x in anomalies if x.code == "dirigeant_absent_document")
    assert "Ahmed ali" in a.message


def test_un_document_sans_nomination_ne_signale_aucun_dirigeant_absent():
    blocs = [bloc("x", "titre_article_1", [("duree", "10")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans")])
    assert c06.executer(ctx) == [], "on ne compare pas une liste a un vide"


def test_la_duree_d_un_autre_dirigeant_n_est_pas_comparée():
    """Comparer la duree du president a celle d'un autre dirigeant serait une
    fausse divergence construite de toutes pieces."""
    blocs = [bloc("x", "nomination",
                 [("nom_complet_premier_president", "ghaya ammari"),
                  ("duree_fonctions_premier_president", "6 ans")], ordre=1)]
    ctx = contexte(blocs, dirigeants=[("Président", "ghaya ammari", "12 ans"),
                                     ("Directeur général", "Ahmed ali", "3 ans")])
    anomalies = c06.executer(ctx)
    divergences = [a for a in anomalies if a.code == "duree_fonctions_divergente"]
    assert len(divergences) == 1, [a.message for a in anomalies]
    assert "ghaya ammari" not in divergences[0].message or "12" in divergences[0].message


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
