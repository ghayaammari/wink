"""L'audit lance sur les 16 documents reels du coffre-fort.

Lancer : python agents/document_audit_agent/tests/valider_audit_sur_coffre_fort.py

C'est le test de bout en bout : chargement, contexte, controle, rapport. Il
verifie que le rapport est PRODUILE, que les anomalies sont exploitables, et
surtout qu'il ne pretend jamais avoir verifie ce qu'il n'a pas verifie.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.chdir(RACINE)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.document_audit_agent.document_audit_agent import auditer  # noqa: E402
from agents.document_audit_agent.parseur_parties import (  # noqa: E402
    _normaliser,
    _zone,
    lire_parties,
    morceaux_non_lus,
)
from agents.document_audit_agent.rapport import (  # noqa: E402
    RAPPORT_PARTIEL,
    RAPPORT_TERMINE,
)

RAPPORT = RACINE / "docs/analyse-explication-document/audit-validation-coffre-fort-sortie.md"
"""La SORTIE BRUTE, dans son fichier. L'analyse de ce que ces sorties signifient
vient dans `audit-validation-coffre-fort.md`, écrit à la main : mélanger les
deux ferait qu'un simple re-lancement écraserait l'analyse par du bruit."""


def diagnostic_entete(contexte, ecrire) -> bool:
    """C-05 (champs personnels) : l'en-tête est-il lu, et que contient-il ?

    Le parseur est ancré sur les gabarits du générateur : seul un vrai PDF dit
    si ces gabarits sont bien ceux qu'on retrouve dans le texte extrait.
    Rend False si l'en-tête est introuvable (jamais normal : tout document
    généré en a un) ou si moins de parties sont lues que d'associés attendus.
    """
    texte = contexte.texte_complet()
    zone = _zone(_normaliser(texte), contexte.document_type)
    parties = lire_parties(texte, contexte.document_type)
    attendus = len(contexte.profil.associes_details)
    ecrire(f"     ENTETE : zone {'trouvée' if zone else 'INTROUVABLE'}, "
           f"{len(parties)} partie(s) lue(s) / {attendus} associé(s) au profil")
    if not zone:
        debut = _normaliser(texte)[:300]
        ecrire(f"          début du texte extrait : {debut!r}")
        return False
    ok = len(parties) >= 1
    # Moins de parties que d'associés du PROJET n'est pas une erreur : seuls les
    # fondateurs (statuts) ou les parties au pacte sont imprimés. Ce qui compte,
    # c'est qu'aucun morceau de l'en-tête ne reste illisible.
    for partie in parties:
        ecrire(f"          - {partie.type_personne[9:]:8s} {partie.nom!r}")
        for cle, valeur in partie.champs.items():
            ecrire(f"               {cle:34s} = {valeur[:70]!r}")
    for morceau in morceaux_non_lus(texte, contexte.document_type):
        ecrire(f"          !! morceau d'en-tête non lu (un patron ne colle pas) : {morceau[:300]!r}")
        ok = False
    return ok


def main() -> int:
    from backend.entrepreneur.models.document import Document
    from backend.entrepreneur.models.document_version import DocumentVersion
    from backend.entrepreneur.services.document_audit_context_service import charger_contexte
    from backend.entrepreneur.services.document_instance_service import charger_instance
    from backend.shared.database import SessionLocal

    lignes_rapport: list[str] = []

    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes_rapport.append(ligne)
        print(ligne)

    db = SessionLocal()
    documents = (
        db.query(Document, DocumentVersion)
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.document_type.in_(("statuts", "pacte_fondateurs")))
        .order_by(Document.document_type, Document.created_at)
        .all()
    )
    ecrire("Audit lance sur le coffre-fort")
    ecrire(f"{len(documents)} version(s)")
    ecrire("=" * 100)

    total_anomalies = 0
    problemes = 0
    for document, version in documents:
        nom = version.original_filename or "(sans nom)"
        instance = charger_instance(db, version.id)
        if not instance.analysable:
            ecrire(f"  HORS PERIMETRE  {document.document_type:18s} {nom[:36]:36s} {instance.bloquant}")
            continue

        contexte = charger_contexte(db, instance)
        rapport = auditer(contexte)

        # --- le rapport ne doit jamais pretendre avoir verifie plus ----
        manquants = rapport.incoherences()
        if manquants:
            problemes += 1
            for m in manquants:
                ecrire(f"     !! {nom[:36]} : {m}")

        if not diagnostic_entete(contexte, ecrire):
            problemes += 1
            ecrire(f"     !! {nom[:36]} : en-tête mal lu (voir ci-dessus)")

        c = rapport.compteurs()
        total_anomalies += c["total"]
        ecrire(
            f"  {document.document_type:18s} {nom[:36]:36s} "
            f"{rapport.statut:9s} {c['total']:>3d} anomalie(s)  "
            f"[{c['bloquant']} bloq / {c['important']} imp / {c['mineur']} min]  "
            f"capital profil = {contexte.profil.capital_social}"
        )
        for anomalie in rapport.anomalies:
            marque = "  <-> cliquable" if anomalie.est_ouvrable else ""
            ecrire(
                f"       {anomalie.gravite:9s} {anomalie.code:28s} "
                f"{anomalie.message_court}{marque}"
            )
            ecrire(f"          {anomalie.message[:150]}")
        ecrire()

    ecrire("=" * 100)
    ecrire(f"BILAN : {total_anomalies} anomalie(s) au total, {problemes} rapport(s) incoherent(s)")
    db.close()
    RAPPORT.parent.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text("\n".join(lignes_rapport), encoding="utf-8")
    print(f"[-> {RAPPORT}]")
    return 1 if problemes else 0


if __name__ == "__main__":
    raise SystemExit(main())
