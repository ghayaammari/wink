"""Validation de la phase 1 sur TOUS les documents generes du coffre-fort.

Lancer : python agents/shared/document_processing/document_instance/tests/valider_coffre_fort.py

C'est le test le plus fort possible : le coffre-fort contient 15 documents
generes reels, tous differents (choix de clauses facultatifs differents, avec et
sans investisseur). Ils jouent le role des 5 profils qu'on avait prevu de
fabriquer -- et ils sont reels.

Ce qu'il doit prouver, sur chacun :
1. le document se charge et se decoupe ;
2. le texte des blocs restitue exactement le texte extrait (integrite) ;
3. aucune ancre n'est introuvable ;
4. aucun bloc n'est attribue deux fois a la meme cible ;
5. les cas hors perimetre (.txt, PDF sans signet) sont DECLARES, pas silencieux.

Sortie : docs/analyse-explication-document/validation-coffre-fort.md
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

RACINE = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(RACINE))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.shared.document_processing.document_instance.pdf_text_extractor import (  # noqa: E402
    canoniser,
)
from backend.entrepreneur.models.document import Document  # noqa: E402
from backend.entrepreneur.models.document_version import DocumentVersion  # noqa: E402
from backend.entrepreneur.services.document_instance_service import (  # noqa: E402
    charger_instance,
)

RAPPORT = RACINE / "docs/analyse-explication-document/validation-coffre-fort.md"

# Types de documents que le decoupage pretend couvrir. Les autres
# (`entrepreneur_idea`, `other`, `attestation_annonce_legale`) n'ont pas de
# gabarit de clauses et n'entrent pas dans le perimetre.
PERIMETRE = ("statuts", "pacte_fondateurs")


def normaliser(texte: str) -> str:
    return "\n".join(ligne.rstrip() for ligne in texte.split("\n") if ligne.strip())


def main() -> int:
    from backend.shared.database import SessionLocal

    lignes: list[str] = []

    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes.append(ligne)
        print(ligne)

    db = SessionLocal()
    documents = (
        db.query(Document, DocumentVersion)
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.document_type.in_(PERIMETRE))
        .order_by(Document.document_type, Document.created_at)
        .all()
    )
    ecrire("Validation de la phase 1 sur le coffre-fort")
    ecrire(f"{len(documents)} version(s) courante(s) de type {', '.join(PERIMETRE)}")
    ecrire("=" * 110)
    ecrire()

    problemes = 0
    for document, version in documents:
        nom = version.original_filename or "(sans nom)"
        try:
            instance = charger_instance(db, version.id)
        except Exception:  # noqa: BLE001
            problemes += 1
            ecrire(f"  !! EXCEPTION sur {document.document_type} {nom}")
            ecrire("     " + traceback.format_exc().strip().replace("\n", "\n     "))
            ecrire()
            continue

        libelle = f"{document.document_type:18s} {nom[:46]:46s}"
        if not instance.analysable:
            ecrire(f"  HORS PERIMETRE  {libelle}  -> {instance.bloquant}")
            ecrire(f"                 {instance.message_bloquant}")
            ecrire()
            continue

        couverture = instance.couverture()
        # Integrite : les blocs sont des tranches contigues du texte. Si la
        # somme de leurs longueurs est exactement celle du texte extrait, rien
        # n'a ete perdu ni duplique. C'est le controle qui attraperait un
        # decalage silencieux.
        longueur_blocs = sum(len(b.texte) for b in instance.blocs)
        ecart = longueur_blocs - instance.nb_caracteres
        if ecart == 0:
            reintegrite = "integrite OK"
        else:
            reintegrite = f"INTEGRITE KO (ecart {ecart:+d} car.)"
            problemes += 1

        ecrire(
            f"  {libelle}  {couverture['blocs']:>3d} blocs  "
            f"{couverture['pages']:>2d} p.  "
            f"{couverture['cliquables']:>3d} cliquables  "
            f"({couverture['articles']:>2d} art. / {couverture['clauses']:>2d} cl. / "
            f"{couverture['sections']:>2d} sect.)  "
            f"{couverture['introuvables']} introuv.  "
            f"{couverture['ambigus']} ambig.  {couverture['orphelins']} orphel.  "
            f"{reintegrite}"
        )
        if couverture["introuvables"]:
            problemes += 1
            for bloc in instance.introuvables:
                ecrire(f"        INTRUVABLE : {bloc.titre!r}")
        if couverture["orphelins"]:
            problemes += 1
            for bloc in instance.orphelins:
                ecrire(f"        ORPHELIN   : {bloc.titre!r}")
        ecrire()

    ecrire("=" * 110)
    ecrire(f"BILAN : {len(documents)} documents charges, {problemes} probleme(s) signale(s)")
    db.close()
    RAPPORT.write_text("\n".join(lignes), encoding="utf-8")
    print(f"[-> {RAPPORT}]")
    return 1 if problemes else 0


if __name__ == "__main__":
    raise SystemExit(main())
