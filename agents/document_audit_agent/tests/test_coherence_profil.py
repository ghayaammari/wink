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


# ------------------------------------------ C-04 : les champs du profil juridique

def un_bloc(nom, valeur, ordre=1, section="titre_article_7"):
    return bloc("x", section, [(nom, valeur)], ordre=ordre)


# --- capital (migré depuis C-03) -----------------------------------------

def test_un_capital_modifie_depuis_la_generation_est_signale():
    ctx = contexte([un_bloc("capital_social", "20000.00")], capital_social=Decimal("25000.00"))
    anomalies = c04.executer(ctx)
    assert codes(anomalies) == ["identite_capital_divergente"], codes(anomalies)
    a = anomalies[0]
    assert a.famille == "OBS" and a.gravite == "important"
    assert a.cible == "titre_article_7" and a.est_ouvrable, "l'anomalie doit etre cliquable"
    assert a.valeur_actuelle == "20000.00"
    assert a.valeur_vivante == "25000.00", "la valeur du profil doit avoir son propre champ"
    assert "20000.00" in a.message and "25000.00" in a.message, a.message
    assert not a.incoherences(), a.incoherences()


def test_un_capital_ecrit_autrement_n_est_pas_une_divergence():
    for figee in ("20 000", "20000.00", "20\xa0000", "20000"):
        ctx = contexte([un_bloc("capital_social", figee)], capital_social=Decimal("20000.00"))
        assert c04.executer(ctx) == [], figee


def test_un_centime_d_ecart_sur_le_capital_est_tolere():
    """Arrondi de lecture du PDF, pas un changement de capital."""
    ctx = contexte([un_bloc("capital_social", "20000.00")], capital_social=Decimal("20000.01"))
    assert c04.executer(ctx) == []


def test_un_vrai_petit_ecart_de_capital_reste_signale():
    ctx = contexte([un_bloc("capital_social", "20000.00")], capital_social=Decimal("20000.50"))
    assert codes(c04.executer(ctx)) == ["identite_capital_divergente"]


def test_le_pacte_nomme_sa_variable_capital_et_accepte_le_suffixe():
    """`capital` (pacte) et non `capital_social` ; `capital#1` est bien `capital`."""
    for nom in ("capital", "capital#1"):
        ctx = contexte(
            [un_bloc(nom, "20\xa0000", section="preambule_sans_investisseurs")],
            document_type="pacte_fondateurs", capital_social=Decimal("25000.00"),
        )
        assert codes(c04.executer(ctx)) == ["identite_capital_divergente"], nom


def test_le_repli_total_capital_des_statuts_est_compare():
    ctx = contexte([un_bloc("total_capital", "20000.00")], capital_social=Decimal("25000.00"))
    assert codes(c04.executer(ctx)) == ["identite_capital_divergente"]


def test_un_capital_jamais_saisi_n_est_pas_signale_ici():
    """Signale par C-03 (`capital_non_renseigne`) : le signaler ici doublerait
    l'anomalie pour un seul fait."""
    ctx = contexte([un_bloc("capital_social", "(capital social non renseigné)")],
                   capital_social=Decimal("20000.00"))
    assert c04.executer(ctx) == []


def test_un_capital_illisible_est_non_comparable_et_non_divergent():
    ctx = contexte([un_bloc("capital_social", "à déterminer")], capital_social=Decimal("20000.00"))
    anomalies = c04.executer(ctx)
    assert codes(anomalies) == ["identite_non_comparable"], codes(anomalies)
    assert "à déterminer" in anomalies[0].incertitude


# --- valeur nominale et nombre d'actions ---------------------------------

def test_la_valeur_nominale_repetee_par_associe_n_est_signalee_qu_une_fois_par_valeur():
    blocs = [bloc("x", "titre_article_6",
                  [("valeur_nominale#1", "10.00"), ("valeur_nominale#2", "10.00"),
                   ("valeur_nominale#3", "10.00")], ordre=1)]
    anomalies = c04.executer(contexte(blocs, valeur_nominale=Decimal("12.00")))
    assert codes(anomalies) == ["identite_valeur_nominale_divergente"], codes(anomalies)


def test_la_valeur_nominale_tolere_un_centime():
    ctx = contexte([un_bloc("valeur_nominale", "10.00")], valeur_nominale=Decimal("10.01"))
    assert c04.executer(ctx) == []


def test_le_nombre_d_actions_est_strict_un_ecart_de_un_est_un_ecart():
    ctx = contexte([un_bloc("nombre_actions", "1000")], nombre_actions=1001)
    assert codes(c04.executer(ctx)) == ["identite_nombre_actions_divergente"]
    assert c04.executer(contexte([un_bloc("nombre_actions", "1000")], nombre_actions=1000)) == []


def test_le_nombre_d_actions_d_un_associe_n_est_pas_le_total():
    """`nombre_actions#1` est un calcul propre a un associe (apport / valeur
    nominale), pas le total de l'Article 6 : le comparer au profil serait faux."""
    ctx = contexte([un_bloc("nombre_actions#1", "500")], nombre_actions=1000)
    assert c04.executer(ctx) == []


def test_le_nombre_d_actions_du_pacte_est_compare():
    ctx = contexte([un_bloc("nombre_actions", "900", section="preambule_sans_investisseurs")],
                   document_type="pacte_fondateurs", nombre_actions=1000)
    assert codes(c04.executer(ctx)) == ["identite_nombre_actions_divergente"]


# --- objet social, partout ------------------------------------------------

def test_l_objet_social_est_compare_dans_les_deux_documents():
    for doc in ("statuts", "pacte_fondateurs"):
        ctx = contexte([un_bloc("activites_societe", "vente de pain")], document_type=doc,
                       objet_social="développement de logiciels")
        assert codes(c04.executer(ctx)) == ["identite_objet_social_divergente"], doc


def test_un_objet_social_ecrit_dans_un_autre_ordre_n_est_pas_une_divergence():
    ctx = contexte([un_bloc("activites_societe", "Logiciels, développement de")],
                   objet_social="développement de logiciels")
    assert c04.executer(ctx) == []


# --- les champs statuts uniquement ----------------------------------------

STATUTS_SEULEMENT = [
    ("duree_societe", "99", "duree_societe", 50, "identite_duree_divergente"),
    ("sigle", "WNK", "sigle", "WK", "identite_sigle_divergente"),
    ("raison_d_etre", "Aider les fondateurs", "raison_d_etre", "Vendre du pain", "identite_raison_d_etre_divergente"),
    ("objectifs_ess", "Inclusion", "objectifs_ess", "Profit", "identite_objectifs_ess_divergente"),
    ("rcs", "Paris", "registered_city", "Lyon", "identite_lieu_immatriculation_divergente"),
]


def test_les_champs_propres_aux_statuts_sont_compares_dans_les_statuts():
    for variable, figee, attribut, vivante, code in STATUTS_SEULEMENT:
        ctx = contexte([un_bloc(variable, figee)], **{attribut: vivante})
        anomalies = c04.executer(ctx)
        assert codes(anomalies) == [code], (variable, codes(anomalies))
        assert anomalies[0].valeur_vivante == str(vivante)


def test_les_champs_propres_aux_statuts_ne_sont_pas_controles_dans_le_pacte():
    """Le pacte n'imprime pas ces champs. Une variable de meme nom (la `duree`
    du pacte est l'inalienabilite, negociee, sans lien avec la duree de la
    societe) ne doit JAMAIS etre comparee au profil."""
    for variable, figee, attribut, vivante, _code in STATUTS_SEULEMENT:
        ctx = contexte([un_bloc(variable, figee)], document_type="pacte_fondateurs",
                       **{attribut: vivante})
        assert c04.executer(ctx) == [], variable


def test_la_duree_de_la_societe_est_stricte():
    assert c04.executer(contexte([un_bloc("duree_societe", "99")], duree_societe=99)) == []
    assert codes(c04.executer(contexte([un_bloc("duree_societe", "99")], duree_societe=98))) == [
        "identite_duree_divergente"
    ]


def test_un_champ_facultatif_jamais_renseigne_est_important_et_non_bloquant():
    ctx = contexte([un_bloc("sigle", "(sigle non renseigné)")], sigle="WNK")
    anomalies = c04.executer(ctx)
    assert codes(anomalies) == ["identite_sigle_non_renseignee"]
    a = anomalies[0]
    assert a.famille == "INT" and a.gravite == "important"
    assert not a.incoherences(), a.incoherences()


def test_une_mention_obligatoire_jamais_renseignee_reste_bloquante():
    ctx = contexte([un_bloc("denomination_sociale", "(dénomination non renseignée)")],
                   legal_name="Wink")
    anomalies = c04.executer(ctx)
    assert [(a.code, a.gravite) for a in anomalies] == [("identite_denomination_non_renseignee", "bloquant")]


def test_un_champ_du_profil_vide_n_est_pas_compare():
    ctx = contexte([un_bloc("sigle", "WNK")], sigle="  ")
    assert c04.executer(ctx) == []


# --- l'adresse vivante, lisible --------------------------------------------

def test_l_adresse_vivante_est_rendue_a_plat_et_non_comme_un_dict():
    ctx = contexte([un_bloc("siege_social", "1 rue de Paris")],
                   registered_address={"ligne1": "12 mhamdia", "ville": "Ben arous"})
    anomalies = c04.executer(ctx)
    assert anomalies[0].valeur_vivante == "12 mhamdia, Ben arous"


# --- garde-fous de la table -------------------------------------------------

def test_tout_attribut_de_la_table_existe_sur_le_profil():
    """Le piege que le code a deja produit : lire un attribut inexistant avec
    `getattr(..., None)` taisait le champ pour tous les dossiers."""
    profil = ProfilEntrepreneur()
    for champ in c04.CHAMPS:
        assert hasattr(profil, champ.attribut), champ.attribut


def test_les_cles_de_la_table_sont_uniques():
    cles = [c.cle for c in c04.CHAMPS]
    assert len(cles) == len(set(cles)) == 13, cles


def test_chaque_anomalie_de_la_table_respecte_le_contrat():
    for champ in c04.CHAMPS:
        figee = type("F", (), {"code_section": "s", "nom_variable": "v", "valeur": "(non renseigné)"})()
        for a in (c04._non_renseignee(champ, figee, "t"),
                  c04._divergente(champ, type("F", (), {"code_section": "s", "nom_variable": "v", "valeur": "a"})(),
                                  "t", "b", type("R", (), {"motif": None})())):
            assert not a.incoherences(), (champ.cle, a.incoherences())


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

# ============================================ C-06 : président PERSONNE MORALE

from types import SimpleNamespace  # noqa: E402

from agents.document_audit_agent.contexte_audit import champs_vivants_officier_pm  # noqa: E402

_PM_VIVANT = {
    "denomination_sociale": "Logo Life", "forme_juridique": "SAS", "capital_social": Decimal("1000"),
    "siege_social": "1 rue A, 75001 Paris", "siren": "123456789",
    "representant": "Ali be anli", "adresse": None,
}


def _bloc_pm(**vars_):
    return [bloc("x", "nomination_premier_president", list(vars_.items()), ordre=1)]


def test_pm_concordant_ne_produit_rien():
    blocs = _bloc_pm(denomination_sociale_premier_president="Logo Life",
                     forme_juridique_premier_president="SAS",
                     capital_premier_president="1 000,00",
                     numero_siren_premier_president="123 456 789",
                     nom_complet_representant_premier_president="Ali be anli")
    ctx = contexte(blocs, officiers_pm={"president": _PM_VIVANT})
    assert [a for a in c06.executer(ctx) if a.code.startswith("dirigeant_pm_")] == []


def test_pm_denomination_modifiee_est_signalee_avec_valeur_vivante():
    ctx = contexte(_bloc_pm(denomination_sociale_premier_president="Autre Corp"),
                   officiers_pm={"president": _PM_VIVANT})
    a = next(x for x in c06.executer(ctx) if x.code == "dirigeant_pm_denomination_sociale_divergente")
    assert a.valeur_vivante == "Logo Life" and a.famille == "OBS"


def test_pm_capital_tolere_un_centime_mais_pas_un_vrai_ecart():
    ok = contexte(_bloc_pm(capital_premier_president="1000.01"), officiers_pm={"president": _PM_VIVANT})
    ko = contexte(_bloc_pm(capital_premier_president="2000"), officiers_pm={"president": _PM_VIVANT})
    assert "dirigeant_pm_capital_social_divergente" not in codes(c06.executer(ok))
    assert "dirigeant_pm_capital_social_divergente" in codes(c06.executer(ko))


def test_pm_placeholder_signale_seulement_si_le_profil_connait_la_donnee():
    blocs = _bloc_pm(numero_siren_premier_president="(non renseigné)",
                     adresse_representant_premier_president="(non renseigné)")
    ctx = contexte(blocs, officiers_pm={"president": _PM_VIVANT})
    cs = codes(c06.executer(ctx))
    assert "dirigeant_pm_siren_non_renseignee" in cs
    assert "dirigeant_pm_adresse_non_renseignee" not in cs, "adresse vivante = None"


def test_pm_sans_president_pm_vivant_on_s_abstient():
    ctx = contexte(_bloc_pm(denomination_sociale_premier_president="Autre Corp"))
    assert not [a for a in c06.executer(ctx) if a.code.startswith("dirigeant_pm_")]


def test_champs_vivants_depuis_l_officier():
    off = SimpleNamespace(denomination_sociale="Logo Life", forme_juridique="SAS", capital_social=1000,
                          siege_social="s", siren="1", adresse="a", representant_prenom="Ali",
                          representant_nom="be anli")
    r = champs_vivants_officier_pm(off)
    assert r["denomination_sociale"] == "Logo Life" and r["representant"] == "Ali be anli"


def test_champs_vivants_associe_president_lit_l_associe_et_pas_l_officier():
    off = SimpleNamespace(denomination_sociale="OFF", representant_prenom="Ali", representant_nom="B")
    asso = SimpleNamespace(type_personne="personne_morale", denomination_sociale="ASSO", capital_social=5)
    r = champs_vivants_officier_pm(off, asso)
    assert r["denomination_sociale"] == "ASSO" and r["representant"] == "Ali B"
    assert r["forme_juridique"] is None, "colonne absente de l'associé : None, comme le générateur"


def test_champs_vivants_associe_personne_physique_donne_none():
    off = SimpleNamespace(representant_prenom="A", representant_nom="B")
    assert champs_vivants_officier_pm(off, SimpleNamespace(type_personne="personne_physique")) is None


# ======================================= C-05 : champs personnels des associés

from agents.document_audit_agent.parseur_parties import lire_parties, morceaux_non_lus  # noqa: E402
from datetime import date  # noqa: E402

_ENTETE_STATUTS = (
    "Logo,\nsociété par actions simplifiée\nau capital de 1 000 euros,\nSiège social : x\n"
    "Société en cours de constitution\n\nLes soussignés,\n\n"
    "1° ghaya ammari, demeurant à 1 rue A, 75001 Paris, né(e) le 01/02/1990 à Tunis, "
    "marié(e) sous le régime de la communauté légale,\n"
    "2° Logo life, SAS au capital de 1 000,00 euros, ayant son siège social à 3 rue C, immatriculée au "
    "Registre du commerce et des sociétés de Paris sous le n° 123456789 représentée par Ali be anli, "
    "es qualités de Président, dûment habilité aux fins des présentes\n\nOnt établi ainsi qu'il suit :"
)
_ENTETE_PACTE = (
    "Entre les soussignés,\n\nghaya ammari, né(e) le 01/02/1990, demeurant à 1 rue A, 75001 Paris et/ou\n"
    "Logo life, SAS au capital de 1000.00 €, ayant son siège social à 3 rue C, immatriculée au Registre du "
    "commerce et des sociétés de Paris sous le numéro 123456789, représentée par Ali be anli, en sa qualité "
    "de Président\nci-après dénommés les « Associés Fondateurs »,\nétant ci-après dénommés individuellement une « Partie »"
)
_PP = {"noms": ["ghaya ammari"], "type_personne": "personne_physique", "date_naissance": date(1990, 2, 1),
       "lieu_naissance": "Tunis", "adresse": "1 rue A, 75001 Paris",
       "situation_et_regime_matrimonial": "marié(e) sous le régime de la communauté légale"}
_PM = {"noms": ["Logo life"], "type_personne": "personne_morale", "type_societe": "SAS",
       "capital_social": Decimal("1000"), "siege_social": "3 rue C", "lieu_immatriculation": "Paris",
       "numero_siren": "123456789", "representant": "Ali be anli", "representant_qualite": "Président"}


def _ctx_assoc(entete, doc="statuts", details=None):
    return contexte([bloc(entete, None, ordre=1)], document_type=doc,
                    associes_details=details if details is not None else [dict(_PP), dict(_PM)])


def _perso(anomalies):
    return [a for a in anomalies if a.code.startswith("associe_") and (
        a.code.endswith("_divergente") or a.code.endswith("_non_renseignee"))
        and a.code not in ("associe_pourcentage_divergent",)]


def test_parseur_statuts_lit_pp_et_pm():
    p = lire_parties(_ENTETE_STATUTS, "statuts")
    assert [x.type_personne for x in p] == ["personne_physique", "personne_morale"]
    assert p[0].champs["lieu_naissance"] == "Tunis" and p[0].champs["adresse"] == "1 rue A, 75001 Paris"
    assert p[1].champs["numero_siren"] == "123456789" and p[1].champs["representant_qualite"] == "Président"


def test_parseur_pacte_lit_pp_et_pm():
    p = lire_parties(_ENTETE_PACTE, "pacte_fondateurs")
    assert [x.nom for x in p] == ["ghaya ammari", "Logo life"]
    assert p[0].champs["date_naissance"] == "01/02/1990" and p[1].champs["type_societe"] == "SAS"


def test_parseur_statuts_ignore_le_et_ou_des_anciens_documents():
    """Constaté sur le coffre-fort : « Et/Ou » imprimé entre groupes PP et PM."""
    t = _ENTETE_STATUTS.replace("communauté légale,\n", "communauté légale Et/Ou\n")
    p = lire_parties(t, "statuts")
    assert p[0].champs["situation_et_regime_matrimonial"] == "marié(e) sous le régime de la communauté légale"
    assert len(p) == 2


def test_morceaux_non_lus_signale_un_patron_qui_ne_colle_pas():
    assert morceaux_non_lus(_ENTETE_STATUTS, "statuts") == []
    casse = _ENTETE_STATUTS.replace("demeurant à", "habitant au")
    assert len(morceaux_non_lus(casse, "statuts")) == 1


def test_pacte_a_deux_parties_alors_que_le_projet_en_a_trois_est_normal():
    """Seules les parties au pacte sont imprimées : pas de morceau non lu."""
    t = ("Entre les soussignés,\n\nghaya ammari, né(e) le 01/02/1990, demeurant à A et/ou\n"
         "ahmed hajjem, né(e) le 12/12/2012, demeurant à Tunis\nci-après dénommés les « Associés Fondateurs »,\n"
         "étant ci-après dénommés individuellement une « Partie »")
    assert len(lire_parties(t, "pacte_fondateurs")) == 2
    assert morceaux_non_lus(t, "pacte_fondateurs") == []


def test_parseur_entete_introuvable_ou_vide():
    assert lire_parties("rien", "statuts") == [] and lire_parties(None, "statuts") == []


def test_associes_concordants_statuts_et_pacte_ne_produisent_rien():
    assert _perso(c05.executer(_ctx_assoc(_ENTETE_STATUTS))) == []
    assert _perso(c05.executer(_ctx_assoc(_ENTETE_PACTE, "pacte_fondateurs"))) == []


def test_une_date_de_naissance_modifiee_est_signalee():
    pp = dict(_PP, date_naissance=date(1991, 3, 4))
    a = next(x for x in _perso(c05.executer(_ctx_assoc(_ENTETE_STATUTS, details=[pp, dict(_PM)]))))
    assert a.code == "associe_date_naissance_divergente" and a.valeur_vivante == "04/03/1991"
    assert a.valeur_actuelle == "01/02/1990" and a.famille == "OBS"


def test_le_pacte_ne_compare_pas_lieu_ni_situation():
    pp = dict(_PP, lieu_naissance="Autre", situation_et_regime_matrimonial="autre")
    assert _perso(c05.executer(_ctx_assoc(_ENTETE_PACTE, "pacte_fondateurs", [pp, dict(_PM)]))) == []


def test_un_siren_et_un_capital_pm_divergents_sont_signales():
    pm = dict(_PM, numero_siren="999999999", capital_social=Decimal("5000"))
    cs = codes(_perso(c05.executer(_ctx_assoc(_ENTETE_STATUTS, details=[dict(_PP), pm]))))
    assert "associe_numero_siren_divergente" in cs and "associe_capital_social_divergente" in cs


def test_capital_pm_ecrit_autrement_n_est_pas_une_divergence():
    pm = dict(_PM, capital_social=Decimal("1000.00"))
    assert _perso(c05.executer(_ctx_assoc(_ENTETE_STATUTS, details=[dict(_PP), pm]))) == []


def test_placeholder_signale_seulement_si_le_profil_connait_la_valeur():
    entete = _ENTETE_STATUTS.replace("à Tunis", "à (lieu de naissance non renseigné)")
    assert "associe_lieu_naissance_non_renseignee" in codes(_perso(c05.executer(_ctx_assoc(entete))))
    pp = dict(_PP, lieu_naissance=None)
    assert _perso(c05.executer(_ctx_assoc(entete, details=[pp, dict(_PM)]))) == []


def test_associe_inconnu_du_projet_n_est_pas_compare_ici():
    assert _perso(c05.executer(_ctx_assoc(_ENTETE_STATUTS, details=[dict(_PM)]))) == []


def test_sans_details_ou_sans_entete_on_s_abstient():
    assert _perso(c05.executer(_ctx_assoc(_ENTETE_STATUTS, details=[]))) == []
    assert _perso(c05.executer(_ctx_assoc("Article 1", details=[dict(_PP)]))) == []


def test_le_pacte_n_a_plus_de_controle_dirigeants():
    from agents.document_audit_agent.document_audit_agent import CONTROLES_PAR_DOCUMENT
    assert c06 not in CONTROLES_PAR_DOCUMENT["pacte_fondateurs"]
    assert c06 in CONTROLES_PAR_DOCUMENT["statuts"]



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
