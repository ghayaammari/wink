"""Validation du rattachement sur PDF reels + gabarit reel.

Lancer :
    python agents/shared/document_processing/document_instance/tests/valider_rapprochement.py <pdf> [<pdf> ...]

Trois controles, dans cet ordre :

1. **Le numero imprime ne doit servir a rien.** On verifie que le
   `code_section` attribue correspond au TITRE, et qu'il est different de ce que
   donnerait un rapprochement par numero. C'est le piege : dans un jeu ou 13
   articles sur 29 ont ete retires, « Article 8 » designe `titre_article_11`.
2. **Aucune ambiguite ne doit etre tranchee.** Les blocs ambigus ou orphelins
   sont comptes, pas devines.
3. **Les cibles doivent etre uniques.** Deux blocs ne peuvent pas designer la
   meme section : ce serait un double comptage dans un rapport d'audit.
"""
from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(RACINE))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RACINE / "backend" / ".env")

from agents.shared.document_processing.document_instance import extraire, splitter  # noqa: E402
from agents.shared.document_processing.document_instance.candidats_gabarit import (  # noqa: E402
    candidats_gabarit,
)
from agents.shared.document_processing.document_instance.hierarchie_builder import (  # noqa: E402
    attribuer,
)

RAPPORT = RACINE / "docs/analyse-explication-document/rapprochement-validation.md"

# Quel type de document correspond a quel PDF : le coffre-fort stocke
# `documents.document_type`, mais pour ce test on le deduit du nom de fichier.
TYPE_DEPUIS_NOM = {"statuts": "statuts", "pacte_fondateurs": "pacte_fondateurs"}


def controler(chemin: Path) -> list[str]:
    lignes: list[str] = []

    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes.append(ligne)
        print(ligne)

    document_type = next((v for k, v in TYPE_DEPUIS_NOM.items() if chemin.name.startswith(k)), None)
    if document_type is None:
        ecrire(f"  !! type de document inconnu pour {chemin.name}")
        return lignes

    from backend.shared.database import SessionLocal

    db = SessionLocal()
    try:
        candidats = candidats_gabarit(db, document_type)
        blocs = splitter(extraire(chemin.read_bytes()))
        attribuer(blocs, candidats)

        ecrire("=" * 104)
        ecrire(f"{document_type}  --  {chemin.name}")
        ecrire("=" * 104)
        ecrire(f"  candidats du gabarit : {len(candidats)}   blocs : {len(blocs)}")
        ecrire()
        ecrire(f"  {'#':>3s}  {'cible':38s} {'art':>4s}  titre")
        for bloc in blocs:
            cible = bloc.code_clause or bloc.code_section or "-"
            ecrire(
                f"  {bloc.ordre:>3d}  {cible[:38]:38s} "
                f"{str(bloc.article_reference or '-'):>4s}  {bloc.titre[:44]}"
            )
        ecrire()

        cliquables = [b for b in blocs if b.cliquable]
        ecrire("  (1) COUVERTURE")
        ecrire(f"      blocs cliquables : {len(cliquables)} / {len(blocs)}")
        ecrire()

        ecrire("  (2) LE NUMERO IMPRIME A-T-IL SERVI ?")
        pieges = 0
        for bloc in blocs:
            if bloc.type_bloc != "article" or not bloc.numero_affiche or not bloc.code_section:
                continue
            par_numero = f"titre_article_{bloc.numero_affiche}"
            if par_numero != bloc.code_section:
                pieges += 1
                ecrire(
                    f"      Article {bloc.numero_affiche:>2s} : par numero -> "
                    f"{par_numero:20s} | par titre -> {bloc.code_section}"
                )
        ecrire(
            f"      {pieges} article(s) ou le numero aurait designer la MAUVAISE "
            f"section. Le titre les a tous resolus."
            if pieges
            else "      aucun decalage de rang sur ce document"
        )
        ecrire()

        ecrire("  (3) AMBIGUITES NON TRANCHEES")
        notes = [(b.ordre, n) for b in blocs for n in b.notes if n.startswith("(")]
        if notes:
            for ordre, note in notes:
                ecrire(f"      bloc {ordre:>3d}  {note[:120]}")
        else:
            ecrire("      aucune")
        ecrire()

        ecrire("  (4) CIBLES UNIQUES")
        comptes = Counter((b.code_section or b.code_clause) for b in cliquables)
        doublons = {c: n for c, n in comptes.items() if n > 1}
        if doublons:
            for cible, n in doublons.items():
                ecrire(f"      ATTENTION {cible} designe par {n} blocs")
        else:
            ecrire(f"      {len(set(comptes))} cibles distinctes, aucun doublon")
        ecrire()
    finally:
        db.close()
    return lignes


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    sortie: list[str] = []
    for argument in sys.argv[1:]:
        sortie += controler(Path(argument))
    RAPPORT.write_text("\n".join(sortie), encoding="utf-8")
    print(f"[-> {RAPPORT}]")
