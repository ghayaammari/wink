"""C-11 `contradictions_clauses` (famille INT, INT-3) : faux client LLM, aucun réseau."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")

import pytest  # noqa: E402

from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit  # noqa: E402
from agents.document_audit_agent.llm_commun import CacheMemoire, ReponseLLMInvalide  # noqa: E402
from agents.document_audit_agent.tools import contradictions_clauses as c11  # noqa: E402

TEXTES = {
    1: "La durée de la société est fixée à quatre-vingt-dix-neuf années à compter de son immatriculation.",
    2: "Le capital social est fixé à mille euros divisé en mille actions de un euro chacune.",
    3: "La société est constituée pour une durée de cinquante années à compter de la signature des statuts.",
}
REGLES = [
    {"code_regle": "specifique", "description_regle": "La clause spéciale l'emporte sur la clause générale.",
     "exemple": "ex1", "base_legale": None},
    {"code_regle": "complementaire", "description_regle": "Les clauses s'interprètent les unes par rapport aux autres.",
     "exemple": "ex2", "base_legale": "C. civ. art. 1189"},
    {"code_regle": "silence", "description_regle": "Le contrat oblige aux suites de l'équité.",
     "exemple": "ex3", "base_legale": "C. civ. art. 1194"},
    {"code_regle": "redaction_ecrit", "description_regle": "Une clause claire ne s'interprète pas.",
     "exemple": "ex4", "base_legale": "C. civ. art. 1192"},
]


def bloc(ordre, texte=None, code="auto", titre=None, page=0, type_bloc="article"):
    """`page` est celle de `BlocAudit.page_debut` : comptée à partir de 0 (0 = page 1)."""
    return BlocAudite(
        ordre=ordre, libelle=f"b{ordre}", type_bloc=type_bloc,
        titre=titre if titre is not None else f"Article {ordre}",
        texte=TEXTES.get(ordre, "") if texte is None else texte, page_debut=page,
        code_section=f"s{ordre}" if code == "auto" else code, code_clause=None,
        article_reference=None, numero_affiche=None)


def ctx(blocs=None, regles=None, appel=None, cache=None, doc="statuts"):
    c = ContexteAudit(document_version_id="v1", document_type=doc, version_number=1,
                      instance=SimpleNamespace(),
                      blocs=blocs if blocs is not None else [bloc(1), bloc(2), bloc(3)],
                      regles_conflict=REGLES if regles is None else regles)
    c.cache_llm = cache
    c.appel_llm = appel
    return c


def contradiction(**surcharge):
    base = {
        "passages": [{"id": 1, "citation": "quatre-vingt-dix-neuf années"},
                     {"id": 3, "citation": "une durée de cinquante années"}],
        "message_court": "Deux durées différentes",
        "message": "L'article 1 dit 99 ans, l'article 3 dit 50 ans.",
        "gravite": "bloquant", "confiance": "haute", "incertitude": "l'un des deux peut être un exemple",
        "code_regle": "specifique",
    }
    base.update(surcharge)
    return base


class FauxLLM:
    """Répond à la détection (`blocs` dans la requête) ou au repli (`passages_en_conflit`)."""

    def __init__(self, contradictions=None, proposition="Vérifiez la durée voulue.", repli_brut=None):
        self.contradictions = [] if contradictions is None else contradictions
        self.proposition = proposition
        self.repli_brut = repli_brut
        self.detections = []
        self.replis = []

    def __call__(self, systeme, utilisateur):
        donnees = json.loads(utilisateur)
        if "blocs" in donnees:
            self.detections.append(donnees)
            return json.dumps({"contradictions": self.contradictions})
        self.replis.append(donnees)
        if self.repli_brut is not None:
            return self.repli_brut
        return json.dumps({"proposition": self.proposition})


def lancer(contradictions, **kw):
    faux = FauxLLM(contradictions, **{k: kw.pop(k) for k in ("proposition", "repli_brut") if k in kw})
    c = ctx(appel=faux, **kw)
    return c11.executer(c), faux, c


# ---------------------------------------------------------------- cas nominal


def test_une_contradiction_avec_regle_tranchante_donne_une_anomalie_int_du_modele():
    [a], faux, _ = lancer([contradiction()])
    assert a.code == "contradiction_clauses" and a.famille == "INT" and a.source == "llm"
    assert a.code_controle == "C-11" and a.qui_intervient == "entrepreneur"
    assert a.incoherences() == []
    assert len(faux.detections) == 1 and faux.replis == [], "1 appel, pas de repli"


def test_la_regle_affichee_est_celle_de_la_base_pas_celle_du_modele():
    [a], _, _ = lancer([contradiction(code_regle="redaction_ecrit")])
    assert a.regle_resolution == "Une clause claire ne s'interprète pas. (Base : C. civ. art. 1192.)"
    assert a.base_legale == "C. civ. art. 1192"


def test_specifique_n_a_pas_de_base_legale():
    [a], _, _ = lancer([contradiction(code_regle="specifique")])
    assert a.base_legale is None
    assert a.regle_resolution == "La clause spéciale l'emporte sur la clause générale."


def test_la_confiance_est_plafonnee_a_moyenne_meme_si_le_modele_dit_haute():
    [a], _, _ = lancer([contradiction(confiance="haute")])
    assert a.confiance == "moyenne"


def test_une_confiance_faible_du_modele_reste_faible():
    [a], _, _ = lancer([contradiction(confiance="faible")])
    assert a.confiance == "faible"


def test_la_localisation_vient_du_code_et_le_premier_passage_est_la_cible():
    [a], _, _ = lancer([contradiction(passages=[
        {"id": 3, "citation": "une durée de cinquante années"},
        {"id": 1, "citation": "quatre-vingt-dix-neuf années"}])])
    assert (a.cible_type, a.cible) == ("article", "s1"), "ordre du document, pas ordre du modèle"
    assert a.cible_libelle == "Article 1 (page 1)"
    assert a.cibles_additionnelles == [
        {"cible_type": "article", "cible": "s3", "cible_libelle": "Article 3 (page 1)"}]


def test_la_page_affichee_part_de_1_alors_que_page_debut_part_de_0():
    blocs = [bloc(1, page=4), bloc(2), bloc(3, page=0)]
    [a], _, _ = lancer([contradiction()], blocs=blocs)
    assert a.cible_libelle == "Article 1 (page 5)"
    assert a.cibles_additionnelles[0]["cible_libelle"] == "Article 3 (page 1)", "la page 1 n'est plus cachée"


def test_un_bloc_sans_page_n_affiche_pas_de_page():
    [a], _, _ = lancer([contradiction()], blocs=[bloc(1, page=None), bloc(2), bloc(3)])
    assert a.cible_libelle == "Article 1"


def test_les_notes_portent_la_phrase_complete_et_pas_le_fragment_du_modele():
    [a], _, _ = lancer([contradiction()])
    assert a.notes[0] == (
        "« La durée de la société est fixée à quatre-vingt-dix-neuf années à compter de son "
        "immatriculation. » — Article 1 (à partir de la page 1)"), "sans texte des pages : la page du titre"


def test_la_page_est_celle_de_la_phrase_quand_elle_est_retrouvee_dans_le_texte_des_pages():
    faux = FauxLLM([contradiction()])
    c = ctx(blocs=[bloc(1), bloc(2), bloc(3)], appel=faux)
    c.instance = SimpleNamespace(pages=[
        "Statuts. " + TEXTES[1] + " " + TEXTES[2],
        "Suite. " + TEXTES[3],
    ])
    [a] = c11.executer(c)
    assert a.cible_libelle == "Article 1 (page 1)"
    assert a.cibles_additionnelles[0]["cible_libelle"] == "Article 3 (page 2)", \
        "le titre est sur la page 1, la phrase sur la page 2"
    assert "à partir de" not in a.notes[1]


def test_page_de_la_phrase_introuvable_le_dit_dans_les_notes_sans_changer_le_libelle():
    faux = FauxLLM([contradiction()])
    c = ctx(blocs=[bloc(1), bloc(2), bloc(3)], appel=faux)
    c.instance = SimpleNamespace(pages=["Un texte sans rapport.", "Un autre."])
    [a] = c11.executer(c)
    assert a.cible_libelle == "Article 1 (page 1)"
    assert "à partir de la page 1" in a.notes[0]


def test_un_sous_titre_est_precede_du_titre_de_son_article():
    blocs = [bloc(1), bloc(2, titre="Sous-titre", type_bloc="section"), bloc(3)]
    [a], _, _ = lancer([contradiction(passages=[
        {"id": 2, "citation": "mille euros divisé en mille actions"},
        {"id": 3, "citation": "une durée de cinquante années"}])], blocs=blocs)
    assert a.cible_libelle == "Article 1 › Sous-titre (page 1)"


def test_un_bloc_sans_code_section_devient_une_cible_document():
    blocs = [bloc(1, code=None), bloc(2), bloc(3)]
    faux = FauxLLM([contradiction()])
    [a] = c11.executer(ctx(blocs=blocs, appel=faux))
    assert (a.cible_type, a.cible) == ("document", None)


def test_les_citations_sont_dans_les_notes():
    [a], _, _ = lancer([contradiction()])
    assert len(a.notes) == 2 and "quatre-vingt-dix-neuf années" in a.notes[0]


def test_la_requete_porte_les_blocs_et_les_regles():
    _, faux, _ = lancer([])
    d = faux.detections[0]
    assert [b["id"] for b in d["blocs"]] == [1, 2, 3]
    assert [r["code_regle"] for r in d["regles"]] == [r["code_regle"] for r in REGLES]


def test_liste_vide_ne_produit_rien_et_ne_pose_aucun_detail():
    anomalies, _, c = lancer([])
    assert anomalies == [] and "C-11" not in c.details_controles


# ------------------------------------------------- règles qui écartent (option A)


@pytest.mark.parametrize("cle", ["complementaire", "silence"])
def test_une_regle_qui_ecarte_supprime_le_constat_et_le_compte(cle):
    anomalies, faux, c = lancer([contradiction(code_regle=cle)])
    assert anomalies == []
    assert "1 rapprochement(s) écarté(s)" in c.details_controles["C-11"]
    assert faux.replis == [], "pas de repli pour un constat supprimé"


def test_on_garde_les_vraies_contradictions_et_on_ecarte_les_autres():
    autre = contradiction(passages=[{"id": 1, "citation": "quatre-vingt-dix-neuf années"},
                                    {"id": 2, "citation": "mille actions de un euro"}],
                          code_regle="complementaire")
    anomalies, _, c = lancer([contradiction(), autre])
    assert len(anomalies) == 1 and "1 rapprochement(s)" in c.details_controles["C-11"]


# ------------------------------------------------------------------- le repli


def test_sans_cle_un_appel_de_repli_donne_une_proposition_en_confiance_faible():
    [a], faux, _ = lancer([contradiction(code_regle=None)])
    assert a.regle_resolution == "Vérifiez la durée voulue."
    assert a.confiance == "faible" and a.base_legale is None
    assert len(faux.replis) == 1
    assert len(faux.replis[0]["passages_en_conflit"]) == 2
    assert a.incoherences() == []


def test_une_cle_inconnue_est_traitee_comme_pas_de_cle():
    [a], faux, _ = lancer([contradiction(code_regle="recence")])
    assert a.confiance == "faible" and len(faux.replis) == 1


def test_repli_invalide_la_contradiction_reste_signalee_sans_proposition():
    [a], _, _ = lancer([contradiction(code_regle=None)], repli_brut="pas du json")
    assert a.regle_resolution is None and a.confiance == "faible"


def test_repli_sans_texte_exploitable_donne_aucune_proposition():
    [a], _, _ = lancer([contradiction(code_regle=None)], repli_brut='{"proposition": "  "}')
    assert a.regle_resolution is None


def test_au_plus_max_replis_appels_de_repli(monkeypatch):
    monkeypatch.setattr(c11, "MAX_REPLIS", 1)
    blocs = [bloc(i, texte=f"Clause numéro {i} avec une valeur propre {i} unique.") for i in range(1, 5)]
    contradictions = [
        contradiction(passages=[{"id": i, "citation": f"valeur propre {i} unique"},
                                {"id": i + 1, "citation": f"valeur propre {i + 1} unique"}], code_regle=None)
        for i in (1, 2, 3)]
    faux = FauxLLM(contradictions)
    anomalies = c11.executer(ctx(blocs=blocs, appel=faux))
    assert len(anomalies) == 3 and len(faux.replis) == 1
    assert [a.regle_resolution for a in anomalies].count(None) == 2, "au-delà du plafond : signalé sans proposition"


# ------------------------------------------------------ preuves (citations, blocs)


def test_une_citation_inventee_fait_tomber_toute_la_contradiction_et_est_comptee():
    mauvaise = contradiction(passages=[{"id": 1, "citation": "quatre-vingt-dix-neuf années"},
                                       {"id": 3, "citation": "une durée de trois cents années exactement"}])
    anomalies, _, c = lancer([mauvaise])
    assert anomalies == []
    assert "1 signalement(s) du modèle écarté(s)" in c.details_controles["C-11"]


def test_une_citation_prise_dans_un_autre_bloc_est_refusee():
    # la citation du bloc 3 est attribuée au bloc 2
    anomalies, _, _ = lancer([contradiction(passages=[
        {"id": 1, "citation": "quatre-vingt-dix-neuf années"},
        {"id": 2, "citation": "une durée de cinquante années"}])])
    assert anomalies == []


def test_une_citation_trop_courte_est_refusee():
    anomalies, _, _ = lancer([contradiction(passages=[
        {"id": 1, "citation": "99 ans"}, {"id": 3, "citation": "50 ans"}])])
    assert anomalies == []


def test_un_identifiant_de_bloc_invente_fait_tomber_la_contradiction():
    anomalies, _, _ = lancer([contradiction(passages=[
        {"id": 1, "citation": "quatre-vingt-dix-neuf années"},
        {"id": 42, "citation": "une durée de cinquante années"}])])
    assert anomalies == []


def test_un_seul_passage_n_est_pas_une_contradiction():
    anomalies, _, _ = lancer([contradiction(passages=[{"id": 1, "citation": "quatre-vingt-dix-neuf années"}])])
    assert anomalies == []


def test_deux_citations_du_meme_bloc_ne_font_pas_deux_passages():
    anomalies, _, _ = lancer([contradiction(passages=[
        {"id": 1, "citation": "quatre-vingt-dix-neuf années"},
        {"id": 1, "citation": "à compter de son immatriculation"}])])
    assert anomalies == []


def test_un_signalement_mal_forme_est_refuse_sans_planter():
    anomalies, _, c = lancer([contradiction(), "n'importe quoi", {"passages": "x"}])
    assert len(anomalies) == 1 and "2 signalement(s)" in c.details_controles["C-11"]


def test_mots_colles_par_l_extraction_pdf_sont_retrouves():
    blocs = [bloc(1, texte="Ladurée de lasociété est de 99 ans à compter de l'immatriculation."),
             bloc(2, texte="La société est créée pour une durée de cinquante années au total.")]
    faux = FauxLLM([contradiction(passages=[
        {"id": 1, "citation": "La durée de la société est de 99 ans à compter"},
        {"id": 2, "citation": "une durée de cinquante années"}])])
    assert len(c11.executer(ctx(blocs=blocs, appel=faux))) == 1


def test_la_meme_paire_signalee_deux_fois_donne_un_seul_constat():
    anomalies, _, _ = lancer([contradiction(), contradiction(message="Autre formulation du même constat.")])
    assert len(anomalies) == 1


# ------------------------------------------------------ texte du modèle contrôlé


def test_un_jugement_inexploitable_donne_un_texte_neutre_construit_par_le_code():
    [a], _, _ = lancer([contradiction(gravite="critique", message_court="")])
    assert a.message_court == "Deux clauses semblent se contredire"
    assert "Article 1 (page 1)" in a.message and "Article 3 (page 1)" in a.message
    assert a.gravite == "important" and a.confiance == "faible" and a.incertitude
    assert a.incoherences() == []


def test_un_message_court_de_plus_de_8_mots_est_remplace():
    [a], _, _ = lancer([contradiction(message_court="Les deux articles sur la durée de la société se contredisent")])
    assert a.message_court == "Deux clauses semblent se contredire"
    assert a.incoherences() == []


def test_un_verdict_global_est_remplace_et_la_contradiction_est_gardee():
    [a], _, _ = lancer([contradiction(message="Les statuts sont conformes sauf la durée, document valide.")])
    assert a.incoherences() == []
    assert a.message.startswith("Les passages suivants")


@pytest.mark.parametrize("champ", ["message", "message_court"])
def test_un_identifiant_de_bloc_dans_le_texte_du_modele_est_remplace_par_les_titres(champ):
    texte = "Bloc 3 vs 1" if champ == "message_court" else "Le bloc 1 dit 99 ans, le bloc 3 dit 50 ans."
    [a], _, _ = lancer([contradiction(**{champ: texte})])
    assert "bloc" not in f"{a.message_court} {a.message}".lower()
    assert a.message_court == "Deux clauses semblent se contredire"
    assert "Article 1 (page 1)" in a.message and "Article 3 (page 1)" in a.message
    assert a.incoherences() == []


def test_le_mot_bloc_sans_numero_n_est_pas_un_identifiant():
    [a], _, _ = lancer([contradiction(message="L'article 1 dit 99 ans, l'article 3 dit 50 ans ; ce bloc de texte diffère.")])
    assert a.message.startswith("L'article 1 dit")


def test_le_prompt_demande_le_francais_et_interdit_l_identifiant_de_bloc():
    assert "FRANÇAIS" in c11._ROLE_DETECTION and "n'écris jamais l'identifiant" in c11._ROLE_DETECTION


# ------------------------------------------------------------ marqueurs [1] / [2]

PASSAGE_1 = {"id": 1, "citation": "quatre-vingt-dix-neuf années"}
PASSAGE_3 = {"id": 3, "citation": "une durée de cinquante années"}


def test_le_prompt_explique_les_marqueurs():
    assert "[1]" in c11._ROLE_DETECTION and "[2]" in c11._ROLE_DETECTION


def test_la_version_du_prompt_a_change_pour_invalider_le_cache():
    assert c11.VERSION_PROMPT.endswith(".3")


def test_les_marqueurs_sont_remplaces_par_le_titre_et_la_page():
    [a], _, _ = lancer([contradiction(
        message_court="[1] contredit [2]",
        message="[1] fixe 99 ans, alors que [2] fixe 50 ans.",
        incertitude="[2] est peut-être un exemple.")])
    assert a.message_court == "Article 1 contredit Article 3"
    assert a.message == "Article 1 (page 1) fixe 99 ans, alors que Article 3 (page 1) fixe 50 ans."
    assert a.incertitude == "Article 3 (page 1) est peut-être un exemple."
    assert "[" not in f"{a.message_court}{a.message}{a.incertitude}"
    assert a.incoherences() == []


def test_le_marqueur_suit_l_ordre_du_modele_pas_celui_du_document():
    """Le modèle liste l'article 3 en premier : « [1] » est l'article 3, alors que la
    cible affichée à l'écran reste le premier passage du DOCUMENT (l'article 1)."""
    [a], _, _ = lancer([contradiction(
        passages=[PASSAGE_3, PASSAGE_1],
        message="[1] fixe 50 ans, [2] fixe 99 ans.")])
    assert a.message == "Article 3 (page 1) fixe 50 ans, Article 1 (page 1) fixe 99 ans."
    assert a.cible_libelle == "Article 1 (page 1)"


def test_un_doublon_dans_la_liste_du_modele_garde_le_rang_des_marqueurs():
    [a], _, _ = lancer([contradiction(
        passages=[PASSAGE_1, {"id": 1, "citation": "quatre-vingt-dix-neuf années"}, PASSAGE_3],
        message="[3] contredit [1].")])
    assert a.message == "Article 3 (page 1) contredit Article 1 (page 1)."


def test_un_marqueur_hors_liste_donne_le_texte_neutre():
    [a], _, _ = lancer([contradiction(message="[1] contredit [3].")])
    assert a.message.startswith("Les passages suivants")
    assert a.message_court == "Deux clauses semblent se contredire"
    assert "[" not in a.message
    assert a.incoherences() == []


def test_un_marqueur_inconnu_dans_le_message_court_donne_le_texte_neutre():
    [a], _, _ = lancer([contradiction(message_court="[1] contredit [7]")])
    assert a.message_court == "Deux clauses semblent se contredire"
    assert a.message.startswith("Les passages suivants")


def test_un_marqueur_inconnu_dans_l_incertitude_donne_le_texte_par_defaut():
    [a], _, _ = lancer([contradiction(incertitude="[9] est peut-être un exemple.")])
    assert "[9]" not in a.incertitude and "à vérifier" in a.incertitude


def test_sans_titre_le_message_court_dit_premier_et_second_passage_dans_l_ordre_du_document():
    blocs = [bloc(1, titre=""), bloc(2), bloc(3, titre="")]
    [a], _, _ = lancer([contradiction(
        passages=[PASSAGE_3, PASSAGE_1], message_court="[1] contredit [2]")], blocs=blocs)
    assert a.message_court == "Le second passage contredit le premier passage"


def test_8_mots_comptes_sur_le_texte_brut_un_marqueur_vaut_un_mot():
    brut = "[1] et [2] se contredisent sur la durée"  # 8 mots
    [a], _, _ = lancer([contradiction(message_court=brut)])
    assert a.message_court == "Article 1 et Article 3 se contredisent sur la durée"
    [b], _, _ = lancer([contradiction(message_court=brut + " ici")])  # 9 mots
    assert b.message_court == "Deux clauses semblent se contredire"


def test_sans_ordre_du_modele_un_marqueur_ne_peut_pas_etre_rattache():
    from agents.document_audit_agent.llm_commun import JugementLLM
    candidat = c11.Candidat(
        passages=[(bloc(1), "x"), (bloc(3), "y")],
        jugement=JugementLLM("[1] contredit [2]", "[1] contredit [2].", "important"),
        code_regle=None)
    emplacements = [c11.localiser([bloc(1), bloc(3)], [], b, "quatre-vingt-dix-neuf années")
                    for b, _ in candidat.passages]
    a = c11._anomalie(candidat, None, None, emplacements)
    assert a.message.startswith("Les passages suivants")


# ------------------------------------------------------------------- périmètre


def test_pacte_ne_produit_rien_et_n_appelle_pas_le_modele():
    faux = FauxLLM([contradiction()])
    assert c11.executer(ctx(appel=faux, doc="pacte_fondateurs")) == []
    assert faux.detections == [] and c11.note_perimetre(ctx(appel=faux, doc="pacte_fondateurs")) is None


def test_sans_regles_le_controle_le_dit_et_n_appelle_pas_le_modele():
    faux = FauxLLM([contradiction()])
    c = ctx(appel=faux, regles=[])
    c.regles_conflict = []
    assert "Aucune règle" in c11.note_perimetre(c)
    assert c11.executer(c) == [] and faux.detections == []


def test_sans_client_llm_le_controle_le_dit():
    c = ctx(appel=None)
    assert "Aucun modèle" in c11.note_perimetre(c)
    assert c11.executer(c) == []


def test_moins_de_deux_blocs_avec_texte_ne_declenche_aucun_appel():
    faux = FauxLLM([contradiction()])
    c = ctx(blocs=[bloc(1), bloc(2, texte="   ")], appel=faux)
    assert c11.executer(c) == [] and faux.detections == []


def test_les_blocs_vides_ne_sont_pas_envoyes():
    faux = FauxLLM([])
    c11.executer(ctx(blocs=[bloc(1), bloc(2, texte=""), bloc(3)], appel=faux))
    assert [b["id"] for b in faux.detections[0]["blocs"]] == [1, 3]


def test_un_detail_d_un_audit_precedent_n_est_pas_conserve():
    faux = FauxLLM([contradiction(code_regle="silence")])
    c = ctx(appel=faux)
    c11.executer(c)
    assert "C-11" in c.details_controles
    faux.contradictions = []
    c11.executer(c)
    assert "C-11" not in c.details_controles


# ------------------------------------------------------------ erreurs et cache


def test_un_json_invalide_apres_nouvel_essai_remonte():
    c = ctx(appel=lambda s, u: "pas du json")
    with pytest.raises(ReponseLLMInvalide):
        c11.executer(c)


def test_une_reponse_sans_la_cle_contradictions_remonte():
    c = ctx(appel=lambda s, u: json.dumps({"autre": []}))
    with pytest.raises(ReponseLLMInvalide):
        c11.executer(c)


def test_le_cache_evite_tout_rappel_au_second_audit():
    cache = CacheMemoire()
    f1 = FauxLLM([contradiction(code_regle=None)])
    r1 = c11.executer(ctx(appel=f1, cache=cache))
    f2 = FauxLLM([contradiction(code_regle=None)])
    r2 = c11.executer(ctx(appel=f2, cache=cache))
    assert f2.detections == [] and f2.replis == [], "second audit : zéro appel"
    assert [(a.message, a.regle_resolution) for a in r1] == [(a.message, a.regle_resolution) for a in r2]


def test_modifier_une_regle_en_base_invalide_le_cache():
    cache = CacheMemoire()
    c11.executer(ctx(appel=FauxLLM([]), cache=cache))
    modifiees = [dict(r) for r in REGLES]
    modifiees[0]["description_regle"] = "Texte de règle modifié."
    f = FauxLLM([])
    c11.executer(ctx(appel=f, cache=cache, regles=modifiees))
    assert f.detections, "règle changée : le cache n'est pas relu"


def test_un_changement_de_version_de_prompt_invalide_le_cache(monkeypatch):
    cache = CacheMemoire()
    c11.executer(ctx(appel=FauxLLM([]), cache=cache))
    monkeypatch.setattr(c11, "VERSION_PROMPT", "autre")
    f = FauxLLM([])
    c11.executer(ctx(appel=f, cache=cache))
    assert f.detections


def test_une_reponse_invalide_n_est_pas_mise_en_cache():
    cache = CacheMemoire()
    with pytest.raises(ReponseLLMInvalide):
        c11.executer(ctx(appel=lambda s, u: "nope", cache=cache))
    f = FauxLLM([])
    c11.executer(ctx(appel=f, cache=cache))
    assert f.detections


# ------------------------------------------- document trop long : couples de lots


def bloc_long(i):
    return bloc(i, texte=f"Clause numéro {i} : valeur propre {i} unique pour la lecture. " + "mot " * 45)


def entre(i, j, **surcharge):
    return contradiction(passages=[
        {"id": i, "citation": f"valeur propre {i} unique pour la lecture"},
        {"id": j, "citation": f"valeur propre {j} unique pour la lecture"}], code_regle="specifique",
        **surcharge)


def contexte_long(monkeypatch, appel=None, cache=None, couples_de=3):
    """6 blocs égaux, budget réglé pour que le document entier NE tienne PAS, ni 2 lots
    (la moitié + la moitié), mais que deux lots de 2 blocs tiennent : 3 lots, 3 appels."""
    blocs = [bloc_long(i) for i in range(1, 7)]
    t = c11._taille_bloc(blocs[0])
    monkeypatch.setattr(c11, "MAX_CARACTERES_REQUETE", c11._taille_fixe(REGLES) + 4 * t + 10)
    return ctx(blocs=blocs, appel=appel, cache=cache)


class FauxParGroupe:
    """Répond `contradictions` (liste de `(ids requis, contradiction)`) si le groupe
    envoyé contient tous les ids requis ; sinon liste vide."""

    def __init__(self, contradictions=(), toujours=False):
        self.contradictions = list(contradictions)
        self.toujours = toujours
        self.groupes = []

    def __call__(self, systeme, utilisateur):
        donnees = json.loads(utilisateur)
        if "blocs" not in donnees:
            return json.dumps({"proposition": "Vérifiez."})
        ids = {b["id"] for b in donnees["blocs"]}
        self.groupes.append(ids)
        return json.dumps({"contradictions": [
            c for requis, c in self.contradictions if self.toujours or requis <= ids]})


def test_un_document_qui_tient_dans_le_budget_part_en_un_seul_groupe():
    c = ctx(appel=FauxLLM())
    [groupe] = c11.planifier(c)
    assert [b.ordre for b in groupe] == [1, 2, 3]


def test_trop_long_pour_un_appel_chaque_couple_de_blocs_se_retrouve_dans_un_groupe(monkeypatch):
    c = contexte_long(monkeypatch)
    plan = c11.planifier(c)
    assert len(plan) == 3
    ordres = [[b.ordre for b in g] for g in plan]
    assert all(o == sorted(o) for o in ordres), "chaque groupe reste dans l'ordre du document"
    for i in range(1, 7):
        for j in range(i + 1, 7):
            assert any(i in o and j in o for o in ordres), f"blocs {i} et {j} jamais comparés"
    for g in plan:
        assert len(c11.construire_requete(g, REGLES)) <= c11.MAX_CARACTERES_REQUETE


def test_le_decoupage_couvre_chaque_bloc_une_fois_et_sans_reordonner():
    blocs = [bloc_long(i) for i in range(1, 8)]
    lots = c11._decouper(blocs, 3)
    assert [b.ordre for lot in lots for b in lot] == list(range(1, 8))


def test_une_contradiction_entre_blocs_eloignes_est_trouvee_en_mode_couples(monkeypatch):
    faux = FauxParGroupe([({1, 6}, entre(1, 6))])
    [a] = c11.executer(contexte_long(monkeypatch, appel=faux))
    assert len(faux.groupes) == 3
    assert a.cible == "s1" and [c["cible"] for c in a.cibles_additionnelles] == ["s6"]
    assert a.incoherences() == []


def test_un_meme_couple_vu_dans_plusieurs_appels_donne_un_seul_constat(monkeypatch):
    faux = FauxParGroupe([({1, 2}, entre(1, 2))])  # 1 et 2 sont ensemble dans 2 groupes sur 3
    anomalies = c11.executer(contexte_long(monkeypatch, appel=faux))
    assert len(anomalies) == 1
    assert sum(1 for g in faux.groupes if {1, 2} <= g) == 2


def test_le_mode_couples_est_dit_avec_sa_limite(monkeypatch):
    c = contexte_long(monkeypatch, appel=FauxParGroupe())
    c11.executer(c)
    detail = c.details_controles["C-11"]
    assert "3 appels" in detail and "trois clauses" in detail


def test_le_mode_normal_ne_dit_rien_de_tel():
    c = ctx(appel=FauxLLM([]))
    c11.executer(c)
    assert "C-11" not in c.details_controles


def test_un_identifiant_hors_du_groupe_envoye_est_refuse(monkeypatch):
    # le modèle cite toujours les blocs 1 et 6 : seul le groupe qui les contient les valide
    faux = FauxParGroupe([({1, 6}, entre(1, 6))], toujours=True)
    c = contexte_long(monkeypatch, appel=faux)
    anomalies = c11.executer(c)
    assert len(anomalies) == 1
    assert "2 signalement(s) du modèle écarté(s)" in c.details_controles["C-11"]


def test_le_cache_evite_tout_rappel_en_mode_couples(monkeypatch):
    cache = CacheMemoire()
    f1 = FauxParGroupe([({1, 6}, entre(1, 6))])
    r1 = c11.executer(contexte_long(monkeypatch, appel=f1, cache=cache))
    f2 = FauxParGroupe([({1, 6}, entre(1, 6))])
    r2 = c11.executer(contexte_long(monkeypatch, appel=f2, cache=cache))
    assert len(f1.groupes) == 3 and f2.groupes == []
    assert [a.message for a in r1] == [a.message for a in r2]


def test_un_document_trop_grand_pour_tout_decoupage_est_declare_non_verifie(monkeypatch):
    monkeypatch.setattr(c11, "MAX_CARACTERES_REQUETE", 100)
    faux = FauxParGroupe([({1, 3}, entre(1, 3))])
    c = ctx(appel=faux)
    assert c11.planifier(c) is None
    assert "trop long" in c11.note_perimetre(c)
    assert c11.executer(c) == [] and faux.groupes == []


def test_un_seul_bloc_plus_grand_que_le_budget_est_declare_non_verifie(monkeypatch):
    monkeypatch.setattr(c11, "MAX_CARACTERES_REQUETE", 3000)
    blocs = [bloc(1, texte="a" * 5000), bloc(2, texte="b" * 200), bloc(3, texte="c" * 200)]
    assert c11.planifier(ctx(blocs=blocs, appel=FauxLLM())) is None


def test_le_plafond_d_appels_est_respecte(monkeypatch):
    c = contexte_long(monkeypatch, appel=FauxParGroupe())
    assert len(c11.planifier(c)) == 3
    monkeypatch.setattr(c11, "MAX_APPELS_DETECTION", 2)
    assert c11.planifier(c) is None
    assert "trop long" in c11.note_perimetre(c)


# ------------------------------------------- unicité en base : `champ` distinctif


def test_deux_contradictions_du_meme_article_ont_des_champs_differents():
    """La base refuse deux lignes (audit, code, cible, champ) égales, `NULL` compris."""
    blocs = [bloc(1), bloc(2), bloc(3)]
    faux = FauxLLM([
        contradiction(),
        contradiction(passages=[
            {"id": 1, "citation": "quatre-vingt-dix-neuf années"},
            {"id": 2, "citation": "mille euros divisé en mille actions"}]),
    ])
    anomalies = c11.executer(ctx(blocs=blocs, appel=faux))
    assert len(anomalies) == 2 and anomalies[0].cible == anomalies[1].cible == "s1"
    cles = {(a.cible, a.champ) for a in anomalies}
    assert len(cles) == 2 and all(a.champ for a in anomalies)
    assert anomalies[0].champ == "En conflit avec : Article 3 (page 1)"


def test_deux_blocs_au_meme_libelle_recoivent_un_suffixe():
    blocs = [bloc(1), bloc(2, titre="Article 3"), bloc(3)]
    faux = FauxLLM([
        contradiction(),
        contradiction(passages=[
            {"id": 1, "citation": "quatre-vingt-dix-neuf années"},
            {"id": 2, "citation": "mille euros divisé en mille actions"}]),
    ])
    anomalies = c11.executer(ctx(blocs=blocs, appel=faux))
    champs = [a.champ for a in anomalies]
    assert len(set(champs)) == 2 and champs[1].endswith(" (2)")


def test_un_champ_trop_long_est_tronque_a_la_taille_de_la_colonne():
    titre_long = "Article très long " + "x" * 400
    blocs = [bloc(1), bloc(2), bloc(3, titre=titre_long)]
    [a], _, _ = lancer([contradiction()], blocs=blocs)
    assert len(a.champ) <= c11.LONGUEUR_MAX_CHAMP
