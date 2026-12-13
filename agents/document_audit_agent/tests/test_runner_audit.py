"""Tests du runner d'audit. Aucun accès base.

Lancer : python agents/document_audit_agent/tests/test_runner_audit.py

Le runner porte les garanties les plus importantes de l'agent, et ce sont des
garanties de **procédure**, pas de résultat :

- l'ordre des contrôles est fixé par le code, et le même à chaque appel ;
- aucun contrôle ne s'arrête sur un résultat, même bloquant ;
- un contrôle en échec devient une entrée de périmètre, pas une perte ;
- un contrôle en échec n'empêche pas les autres de tourner ;
- un profil inexploitable est DIT, sinon « 0 anomalie » se lit « tout va bien ».

C'est exactement ce que le coffre-fort a Allowed de vérifier sans base : un
audit qui se trompe est toujours reproductible.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from agents.document_audit_agent import document_audit_agent as runner  # noqa: E402
from agents.document_audit_agent.anomalie import Anomalie  # noqa: E402
from agents.document_audit_agent.contexte_audit import (  # noqa: E402
    BlocAudite,
    ContexteAudit,
    ProfilEntrepreneur,
)
from agents.document_audit_agent.rapport import (  # noqa: E402
    PERIMETRE_AVEC_ANOMALIES,
    PERIMETRE_NON_EFFECTUE,
    PERIMETRE_SANS_ANOMALIE,
    RAPPORT_PARTIEL,
    RAPPORT_TERMINE,
)


@dataclass
class InstanceFactice:
    document_version_id: str = "v1"
    document_type: str = "statuts"
    version_number: int | None = 1
    blocs: list = None

    def couverture(self) -> dict:
        return {"blocs": len(self.blocs or [])}


def bloc(valeurs=()) -> BlocAudite:
    return BlocAudite(
        ordre=0, libelle="b", type_bloc="article", titre="Article 1",
        texte="texte", page_debut=1, code_section="titre_article_1",
        code_clause=None, article_reference=None, numero_affiche=None,
        valeurs=list(valeurs),
    )


def contexte(blocs=None, document_type="statuts", **profil_kwargs) -> ContexteAudit:
    blocs = blocs if blocs is not None else [bloc()]
    return ContexteAudit(
        document_version_id="v1",
        document_type=document_type,
        version_number=1,
        instance=InstanceFactice(document_type=document_type, blocs=blocs),
        blocs=blocs,
        profil=ProfilEntrepreneur(**profil_kwargs),
    )


def controleur(code, nom, anomalies=None, leve=None):
    """Un contrôle de test, avec la même surface qu'un vrai."""
    def executer(ctx, precedents=None):
        if leve is not None:
            raise leve
        return list(anomalies or [])

    return SimpleNamespace(
        CODE_CONTROLE=code, LIBELLE=f"Controle {code}", NOM=nom, executer=executer
    )


def une_anomalie(code="x", valeur="v", cible="titre_article_1", libelle="Article 1",
                 message="message"):
    return Anomalie(
        code=code,
        message_court="court",
        message=message,
        code_controle="C-99",
        famille="INT",
        cible=cible,
        cible_libelle=libelle,
        valeur_actuelle=valeur,
    )


# ------------------------------------------------------------------ le rapport

def test_un_document_avec_controle_sans_anomalie_passe_le_perimetre():
    rapport = runner.auditer(contexte())
    assert rapport.statut == RAPPORT_TERMINE
    assert rapport.compteurs()["total"] == 0
    assert len(rapport.perimetre) == len(runner.CONTROLES_PAR_DOCUMENT["statuts"])


def test_un_type_de_document_sans_controle_le_dit_explicitement():
    """Un type de document dont on ne sait rien dire n'est pas un document
    conforme : c'est un document NON AUDITE, et le rapport doit le dire."""
    rapport = runner.auditer(contexte(document_type="statuts_sca"))
    assert len(rapport.perimetre) == 1
    assert rapport.perimetre[0].statut == PERIMETRE_NON_EFFECTUE
    assert "statuts_sca" in rapport.perimetre[0].detail
    assert rapport.compteurs()["total"] == 0


# ------------------------------------------------------ l'ordre des controles

def test_tous_les_controles_sont_lances_meme_si_un_trouve_une_anomalie():
    """Pas d'arret au premier probleme. Un controle qui signale 10 anomalies
    n'empeche pas les 3 suivants de tourner — sinon le rapport ne voudrait rien
    dire sur le reste du document."""
    original = runner.CONTROLES_PAR_DOCUMENT["statuts"]
    appeles = []

    def fabrique(code):
        def executer(ctx, precedents=None):
            appeles.append(code)
            return [une_anomalie(code=code)]
        return SimpleNamespace(CODE_CONTROLE=code, LIBELLE=code, NOM=code.lower(),
                               executer=executer)

    runner.CONTROLES_PAR_DOCUMENT["statuts"] = [fabrique(f"C-{i}") for i in range(4)]
    try:
        rapport = runner.auditer(contexte())
    finally:
        runner.CONTROLES_PAR_DOCUMENT["statuts"] = original
    assert appeles == ["C-0", "C-1", "C-2", "C-3"], appeles
    assert rapport.compteurs()["total"] == 4


def test_un_controle_en_echec_ne_bloque_pas_les_autres():
    """Le point de conception le plus important : un controle qui leve ne doit
    pas faire perdre les 3 autres, qui sont exacts. Il devient une entree de
    perimetre, et le rapport passe en partiel."""
    original = runner.CONTROLES_PAR_DOCUMENT["statuts"]
    bon = controleur("C-01", "bon", [une_anomalie()])
    mauvais = controleur("C-02", "mauvais", leve=RuntimeError("boum"))
    runner.CONTROLES_PAR_DOCUMENT["statuts"] = [mauvais, bon]
    try:
        rapport = runner.auditer(contexte())
    finally:
        runner.CONTROLES_PAR_DOCUMENT["statuts"] = original
    assert rapport.statut == RAPPORT_PARTIEL
    assert rapport.compteurs()["total"] == 1, "le controle sain a bien produit"
    statuts = {p.code_controle: p.statut for p in rapport.perimetre}
    assert statuts["C-02"] == PERIMETRE_NON_EFFECTUE
    assert "boum" in next(
        p.detail for p in rapport.perimetre if p.code_controle == "C-02"
    )


def test_le_rapport_ne_claim_jamais_plus_de_controles_quil_n_en_a_eur():
    rapport = runner.auditer(contexte())
    codes = [p.code_controle for p in rapport.perimetre]
    for controle in runner.CONTROLES_PAR_DOCUMENT["statuts"]:
        assert controle.CODE_CONTROLE in codes, controle.CODE_CONTROLE
    assert not rapport.incoherences(), rapport.incoherences()


# -------------------------------------------------------------- le de-doublonnage

def test_les_anomalies_identiques_sont_regroupees_avec_leurs_emplacements():
    """Mesuré sur le coffre-fort : quatre messages identiques pour un seul
    document. L'utilisateur verrait quatre fois la meme alerte. Le regroupement
    ne doit RIEN cacher : les emplacements restent énumérés."""
    original = runner.CONTROLES_PAR_DOCUMENT["statuts"]
    quatre = controleur(
        "C-01", "capital",
        [
            une_anomalie("capital_non_renseigne", "(capital non renseigné)",
                         "titre_article_6", "Article 6 - Apports"),
            une_anomalie("capital_non_renseigne", "(capital non renseigné)",
                         "titre_article_7", "Article 7 - Capital"),
            une_anomalie("capital_non_renseigne", "(capital non renseigné)",
                         "titre_article_7", "Article 7 - Capital"),
        ],
    )
    runner.CONTROLES_PAR_DOCUMENT["statuts"] = [quatre]
    try:
        rapport = runner.auditer(contexte())
    finally:
        runner.CONTROLES_PAR_DOCUMENT["statuts"] = original
    assert rapport.compteurs()["total"] == 1, "un seul message a l'utilisateur"
    note = next(n for n in rapport.anomalies[0].notes if "emplacements" in n)
    assert "Article 6" in note and "Article 7" in note, note


def test_deux_valeurs_differentes_ne_sont_pas_regroupees():
    """Le regroupement porte sur le code ET la valeur. Deux constats reels
    distincts doivent rester deux constats."""
    original = runner.CONTROLES_PAR_DOCUMENT["statuts"]
    deux = controleur(
        "C-01", "capital",
        [
            une_anomalie("capital_non_renseigne", "(capital social non renseigné)"),
            une_anomalie("capital_non_renseigne", "(montant du capital non renseigné)"),
        ],
    )
    runner.CONTROLES_PAR_DOCUMENT["statuts"] = [deux]
    try:
        rapport = runner.auditer(contexte())
    finally:
        runner.CONTROLES_PAR_DOCUMENT["statuts"] = original
    assert rapport.compteurs()["total"] == 2


def test_deux_messages_differents_ne_sont_pas_regroupes_meme_a_valeur_egale():
    """LE bug que le coffre-fort a produit.

    `filet_placeholders` signale chaque placeholder imprime dans le document,
    et les 14 portaient `valeur_actuelle = "Non renseigné"`. En groupant sur
    `(code, valeur)`, les 14 sont devenues 1 : quatorze constats reels ont ete
    perdus sans qu'aucune trace ne subsiste.

    Le message est ce que l'utilisateur lit : deux messages differents sont
    deux constats.
    """
    original = runner.CONTROLES_PAR_DOCUMENT["statuts"]
    quatorze = controleur(
        "C-08", "placeholders",
        [
            une_anomalie(
                "document_texte_manquant",
                "Non renseigné",
                "equipe_capital",
                message=f"Le document imprime « ({champ} non renseigné) ».",
            )
            for champ in (
                "capital", "date de naissance", "siège", "durée", "nombre d'actions",
                "valeur nominale", "objet", "activité", "répartition", "montant",
                "apport", "date de clôture", "président", "commissaire",
            )
        ],
    )
    runner.CONTROLES_PAR_DOCUMENT["statuts"] = [quatorze]
    try:
        rapport = runner.auditer(contexte())
    finally:
        runner.CONTROLES_PAR_DOCUMENT["statuts"] = original
    assert rapport.compteurs()["total"] == 14, (
        f"14 placeholders differents sont devenus "
        f"{rapport.compteurs()['total']} anomalie(s)"
    )


# -------------------------------------------------------------- le profil vide

def test_un_profil_inexploitable_est_dit_dans_le_perimetre():
    """C'est LA garantie qui empeche le faux silence. Sans profil, les controles
    « profil <-> document » n'ont rien a opposer au document et rendent une
    liste vide — indiscernable d'un dossier conforme. Le perimetre doit le dire,
    entree par entree, pour les controles concernes."""
    rapport = runner.auditer(contexte())
    sur_profil = {
        controle.LIBELLE
        for controle in runner.CONTROLES_PAR_DOCUMENT["statuts"]
        if runner._compare_au_profil(controle)
    }
    assert sur_profil, "aucun controle ne se compare au profil : test meaningless"
    vues = set()
    for entree in rapport.perimetre:
        if entree.libelle not in sur_profil:
            continue
        vues.add(entree.libelle)
        assert entree.detail and "profil" in entree.detail, (
            f"{entree.code_controle} : le profil inexploitable n'est pas dit"
        )
    assert vues == sur_profil, f"controles non couverts : {sur_profil - vues}"


def test_un_profil_exploitable_ne_produit_pas_ces_reserves():
    rapport = runner.auditer(
        contexte(legal_name="Wink", capital_social=Decimal("20000"))
    )
    for entree in rapport.perimetre:
        assert not (entree.detail and "Aucune donnée de profil" in entree.detail), (
            f"{entree.code_controle} annonce un profil absent alors qu'il y en a un"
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
