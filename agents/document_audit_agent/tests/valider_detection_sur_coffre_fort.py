"""Test de DÉTECTION sur les documents réels du coffre-fort.

Lancer : python agents/document_audit_agent/tests/valider_detection_sur_coffre_fort.py

## Ce que ce script prouve (et que `valider_audit_sur_coffre_fort.py` ne prouve pas)

Le script d'audit montre ce que les contrôles TROUVENT sur vos données. Il ne
dit pas s'ils trouveraient une erreur qu'on y mettrait. Ici, pour chaque vrai
PDF, on prend le profil vivant chargé depuis la base, on le **modifie en
mémoire** (jamais en base) champ par champ, et on vérifie que le contrôle
concerné signale exactement cette divergence — et que le profil non modifié ne
la signalait pas déjà.

Verdicts par essai :
- OK  : la divergence injectée est détectée ;
- RATE: le contrôle ne l'a PAS détectée → bug ou parseur qui ne colle pas ;
- N/A : essai impossible sur ce document (champ vide côté profil, valeur
  imprimée « non renseignée », ou déjà divergente dans vos données réelles).
Code de sortie 1 s'il y a au moins un RATE.
"""
from __future__ import annotations

import copy
import os
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.chdir(RACINE)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.document_audit_agent.compareurs import est_placeholder, extraire_repartition, jetons  # noqa: E402
from agents.document_audit_agent.parseur_parties import lire_parties  # noqa: E402
from agents.document_audit_agent.tools import coherence_associes as c05  # noqa: E402
from agents.document_audit_agent.tools import coherence_dirigeants as c06  # noqa: E402
from agents.document_audit_agent.tools import coherence_identite as c04  # noqa: E402

SORTIE = RACINE / "docs/analyse-explication-document/audit-detection-coffre-fort-sortie.md"
INJECTE = "ZZZ valeur injectée"


def _codes(tool, contexte) -> set[str]:
    return {a.code for a in tool.executer(contexte)}


def _avec_profil(contexte, profil):
    copie = copy.copy(contexte)
    copie.profil = profil
    return copie


def _muter_valeur(cle: str, valeur):
    """Une valeur vivante différente, de même nature. `None` si impossible."""
    if valeur is None or valeur == "":
        return None
    if cle in ("forme_juridique", "type_societe"):
        return "SARL" if "sarl" not in str(valeur).lower() else "SAS"
    if cle == "siren" or cle == "numero_siren":
        return "999999999" if "999999999" not in str(valeur) else "111111111"
    if isinstance(valeur, bool):
        return None
    if isinstance(valeur, Decimal):
        return valeur + Decimal("1234")
    if isinstance(valeur, int):
        return valeur + 7
    if isinstance(valeur, date):
        return valeur + timedelta(days=1)
    if isinstance(valeur, dict):
        return {**valeur, "rue": INJECTE}
    return INJECTE


def _imprime_c04(contexte, champ) -> list[str]:
    """Les valeurs réellement imprimées pour ce champ d'identité (figées)."""
    noms = champ.variables.get(contexte.document_type, ())
    vus = []
    for bloc in contexte.blocs:
        for figee in bloc.valeurs_nommees(noms, suffixe=champ.suffixe):
            if (figee.valeur or "").strip():
                vus.append(figee.valeur.strip())
    return vus


def _non_applicable(imprimes: list[str]) -> str | None:
    """Pourquoi l'essai n'a pas de sens, ou None s'il est applicable."""
    if not imprimes:
        return "variable absente du document : rien à comparer"
    if all(est_placeholder(v) for v in imprimes):
        return f"document imprime « non renseigné » ({imprimes[0][:40]})"
    if not any(jetons(v) or any(c.isdigit() for c in v) for v in imprimes if not est_placeholder(v)):
        return f"valeur imprimée sans mot ni chiffre ({imprimes[0][:20]!r}) : non comparable"
    return None


def _imprime_c05(contexte, det, cle) -> list[str]:
    """La valeur imprimée dans l'en-tête pour ce champ de cet associé."""
    sorties = []
    for partie in lire_parties(contexte.texte_complet(), contexte.document_type):
        if any(c05._memes_personne(n, partie.nom) for n in det["noms"]) and cle in partie.champs:
            sorties.append(partie.champs[cle])
    return sorties


def _part_imprimee(contexte, nom) -> list[str]:
    sorties = []
    for _bloc, figee in c05._valeurs(contexte, c05.VARIABLE_REPARTITION):
        for part in extraire_repartition(figee.valeur):
            if c05._memes_personne(nom, part.nom) and part.pourcentage:
                sorties.append(str(part.pourcentage))
    return sorties


def essais(contexte) -> list[tuple[str, str, str]]:
    """(libellé, verdict, détail) pour un contexte."""
    resultats: list[tuple[str, str, str]] = []

    def essayer(libelle, tool, profil_modifie, code_attendu, base: set[str], imprimes: list[str]):
        raison = _non_applicable(imprimes)
        if raison:
            resultats.append((libelle, "N/A", raison))
            return
        if code_attendu in base:
            resultats.append((libelle, "N/A", "déjà signalé sur vos données réelles"))
            return
        apres = _codes(tool, _avec_profil(contexte, profil_modifie))
        if code_attendu in apres:
            resultats.append((libelle, "OK", code_attendu))
        else:
            resultats.append((libelle, "RATE",
                              f"{code_attendu} attendu, obtenu {sorted(apres - base) or 'rien de nouveau'} "
                              f"· imprimé (distinct) : {sorted({v[:60] for v in imprimes})[:6]}"))

    # ------------------------------------------------ C-04 : identité
    base04 = _codes(c04, contexte)
    for champ in c04.CHAMPS:
        if contexte.document_type not in champ.variables:
            continue
        actuel = getattr(contexte.profil, champ.attribut)
        neuf = _muter_valeur(champ.cle, actuel)
        libelle = f"C-04 identité · {champ.cle}"
        if neuf is None:
            resultats.append((libelle, "N/A", "valeur vivante vide : le contrôle s'abstient"))
            continue
        profil = copy.deepcopy(contexte.profil)
        setattr(profil, champ.attribut, neuf)
        essayer(libelle, c04, profil, f"identite_{champ.cle}_divergente", base04, _imprime_c04(contexte, champ))

    # ------------------------------------------------ C-05 : associés
    base05 = _codes(c05, contexte)
    for i, det in enumerate(contexte.profil.associes_details):
        champs = c05.CHAMPS_PM if det["type_personne"] == "personne_morale" else c05.CHAMPS_PP
        nom = (det["noms"] or ["?"])[0]
        for champ in champs:
            if contexte.document_type not in champ.documents:
                continue
            neuf = _muter_valeur(champ.cle, det.get(champ.cle))
            libelle = f"C-05 associé « {nom} » · {champ.cle}"
            if neuf is None:
                resultats.append((libelle, "N/A", "valeur vivante vide"))
                continue
            profil = copy.deepcopy(contexte.profil)
            profil.associes_details[i][champ.cle] = neuf
            essayer(libelle, c05, profil, f"associe_{champ.cle}_divergente", base05,
                    _imprime_c05(contexte, det, champ.cle))

    for i, (nom, pct, _t, _p) in enumerate(contexte.profil.associes):
        libelle = f"C-05 pourcentage · {nom}"
        if pct is None:
            resultats.append((libelle, "N/A", "pourcentage vivant vide"))
            continue
        profil = copy.deepcopy(contexte.profil)
        profil.associes[i] = (nom, pct + Decimal("3"), _t, _p)
        essayer(libelle, c05, profil, "associe_pourcentage_divergent", base05, _part_imprimee(contexte, nom))

    # ------------------------------------------------ C-06 : président personne morale
    if contexte.document_type == "statuts":
        base06 = _codes(c06, contexte)
        vivant = contexte.profil.officiers_pm.get("president")
        if not vivant:
            resultats.append(("C-06 président personne morale", "N/A",
                              "aucun président personne morale dans ce projet : cas NON testable sur ces données"))
        else:
            for champ in c06.CHAMPS_PRESIDENT_PM:
                neuf = _muter_valeur(champ.cle, vivant.get(champ.cle))
                libelle = f"C-06 président PM · {champ.cle}"
                if neuf is None:
                    resultats.append((libelle, "N/A", "valeur vivante vide"))
                    continue
                profil = copy.deepcopy(contexte.profil)
                profil.officiers_pm["president"][champ.cle] = neuf
                essayer(libelle, c06, profil, f"dirigeant_pm_{champ.cle}_divergente", base06,
                        [f.valeur for _b, f in c06._valeurs(contexte, (champ.variable,)) if f.valeur])
    return resultats


def main() -> int:
    from backend.entrepreneur.models.document import Document
    from backend.entrepreneur.models.document_version import DocumentVersion
    from backend.entrepreneur.services.document_audit_context_service import charger_contexte
    from backend.entrepreneur.services.document_instance_service import charger_instance
    from backend.shared.database import SessionLocal

    lignes: list[str] = []

    def ecrire(*m) -> None:
        ligne = " ".join(str(x) for x in m)
        lignes.append(ligne)
        print(ligne)

    db = SessionLocal()
    documents = (
        db.query(Document, DocumentVersion)
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.document_type.in_(("statuts", "pacte_fondateurs")))
        .order_by(Document.document_type, Document.created_at)
        .all()
    )
    ecrire(f"Test de détection : {len(documents)} version(s)")
    ecrire("=" * 100)
    totaux = {"OK": 0, "RATE": 0, "N/A": 0}
    for document, version in documents:
        nom = version.original_filename or "(sans nom)"
        instance = charger_instance(db, version.id)
        if not instance.analysable:
            ecrire(f"HORS PERIMETRE {document.document_type} {nom[:40]}")
            continue
        contexte = charger_contexte(db, instance)
        ecrire(f"{document.document_type:18s} {nom[:50]}")
        for libelle, verdict, detail in essais(contexte):
            totaux[verdict] += 1
            if verdict != "N/A" or "NON testable" in detail:
                ecrire(f"   {verdict:5s} {libelle:60s} {detail}")
        ecrire("")
    ecrire("=" * 100)
    ecrire(f"BILAN : {totaux['OK']} détecté(s), {totaux['RATE']} RATÉ(S), {totaux['N/A']} non applicable(s)")
    db.close()
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"[-> {SORTIE}]")
    return 1 if totaux["RATE"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
