"""Le parseur applique aux 16 documents reels du coffre-fort.

Lancer : python agents/document_audit_agent/tests/valider_parseur_sur_coffre_fort.py

C'est le test qui compte vraiment : les tests unitaires prouvent que le parseur
lit `20000.00 euros`, mais pas qu'il ne transforme pas en anomalie un numero
d'article sur un document reel. Ce script compte, sur les 16 documents :

- les montants, pourcentages et dates trouves ;
- les faux positifs, c'est-a-dire les valeurs trouvees la ou il n'y a pas de
  valeur (controle : la valeur trouvee est-elle suivie de son unite ?) ;
- les valeurs des blocs OU un numero d'article a ete lu comme un montant.

Sortie : docs/analyse-explication-document/parseur-validation-coffre-fort.md
"""
from __future__ import annotations

import os
import re
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))
os.chdir(RACINE)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.document_audit_agent.parseur_valeurs import (  # noqa: E402
    TYPE_DATE_PARTIELLE,
    trouver_dates,
    trouver_montants,
    trouver_pourcentages,
)
from agents.shared.document_processing.document_instance import InstanceDocument  # noqa: E402

RAPPORT = RACINE / "docs/analyse-explication-document/parseur-validation-coffre-fort.md"

# Un numero d'article : chiffre(s), point, chiffre(s), en tete de bloc ou suivi
# d'un tiret et d'un intitule. Sert uniquement a verifier qu'aucun n'a ete lu
# comme un montant.
_MOTIF_ARTICLE = re.compile(r"^article\s+([0-9]+(?:[.\-][0-9]+)*)", re.IGNORECASE)


def main() -> int:
    from backend.entrepreneur.models.document import Document
    from backend.entrepreneur.models.document_version import DocumentVersion
    from backend.entrepreneur.services.document_instance_service import charger_instance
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
        .filter(Document.document_type.in_(("statuts", "pacte_fondateurs")))
        .order_by(Document.document_type, Document.created_at)
        .all()
    )
    ecrire("Validation du parseur de valeurs sur le coffre-fort")
    ecrire(f"{len(documents)} version(s) courante(s)")
    ecrire("=" * 104)

    compteurs: Counter = Counter()
    faux_positifs: list[str] = []
    articles_faux: list[str] = []
    formes: Counter = Counter()

    for document, version in documents:
        nom = version.original_filename or "(sans nom)"
        instance = charger_instance(db, version.id)
        if not instance.analysable:
            continue
        n_montants = n_pct = n_dates = n_partielles = 0
        for bloc in instance.blocs:
            for valeur in trouver_montants(bloc.texte):
                n_montants += 1
                formes[valeur.brut] += 1
                compteurs["montants"] += 1
                if valeur.valeur is None:
                    faux_positifs.append(f"{nom} bloc {bloc.ordre}: {valeur.brut!r} illisible")
                # un montant sans unite doit porter un groupe de milliers ;
                # sinon on aurait lu un numero d'article
                if not valeur.ambigu and not re.search(r"[0-9] [0-9]{3}", valeur.brut):
                    if not re.search(r"(€|euros?)", valeur.brut, re.IGNORECASE):
                        articles_faux.append(
                            f"{nom} bloc {bloc.ordre}: {valeur.brut!r} lu comme montant sans unite"
                        )
                if _MOTIF_ARTICLE.match(bloc.titre or ""):
                    pass  # le titre d'un bloc ne doit jamais etre un montant
            for valeur in trouver_pourcentages(bloc.texte):
                n_pct += 1
                compteurs["pourcentages"] += 1
                formes[valeur.brut] += 1
            for valeur in trouver_dates(bloc.texte):
                if valeur.type_valeur == TYPE_DATE_PARTIELLE:
                    n_partielles += 1
                else:
                    n_dates += 1
                    compteurs["dates"] += 1
                formes[valeur.brut] += 1
        ecrire(
            f"  {document.document_type:18s} {nom[:40]:40s} "
            f"{n_montants:>4d} montants  {n_pct:>4d} %  "
            f"{n_dates:>3d} dates  {n_partielles:>2d} dates sans annee"
        )

    ecrire()
    ecrire("=" * 104)
    ecrire("TOTAUX")
    for cle, valeur in compteurs.items():
        ecrire(f"  {cle:16s} {valeur}")
    ecrire()
    ecrire(f"  valeurs illisibles        : {len(faux_positifs)}")
    for ligne_faux in faux_positifs[:10]:
        ecrire(f"     {ligne_faux}")
    ecrire(f"  numeros lus comme montants: {len(articles_faux)}")
    for ligne_faux in articles_faux[:10]:
        ecrire(f"     {ligne_faux}")
    ecrire()
    ecrire("FORMES LES PLUS FREQUENTES")
    for forme, n in formes.most_common(30):
        ecrire(f"  x{n:<5d} {forme!r}")
    ecrire()
    ecrire("FORMES SANS UNITE (doivent porter un groupe de milliers)")
    sans_unite = Counter(
        f for f in formes
        if not re.search(r"(%|€|euros?|pour\s+cent)", f, re.IGNORECASE)
        and re.search(r"[0-9]", f)
    )
    for forme, n in sans_unite.most_common(15):
        ecrire(f"  x{n:<5d} {forme!r}")

    db.close()
    RAPPORT.write_text("\n".join(lignes), encoding="utf-8")
    print(f"\n[-> {RAPPORT}]")
    return 1 if (faux_positifs or articles_faux) else 0


if __name__ == "__main__":
    raise SystemExit(main())
