"""Validation du decoupage sur des PDF reels.

Lancer :
    python agents/shared/document_processing/document_instance/tests/valider_sur_pdf.py <pdf> [<pdf> ...]

Le but n'est pas de "voir si ca marche" mais de verifier trois invariants, qui
sont les seules choses qui peuvent casser en silence :

1. **Aucun bloc mal localise.** Tout ce qui n'est pas explicitement signale
   comme `titre_absent` doit etre present et dans l'ordre.
2. **Le texte concatene des blocs retrouve le texte du PDF** (aux coupures
   pres). Un bloc qui avale le suivant, ou qui en oublie un, rompt l'egalite.
3. **Le type de bloc est coherent avec le document** : que des `article` pour un
   document qui n'imprime que des articles, `article` + `clause` pour un
   document qui imprime aussi les clauses.

Ne modifie rien. Ecrit un rapport dans `docs/analyse-explication-document/`.
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(RACINE))

from agents.shared.document_processing.document_instance import extraire, splitter  # noqa: E402

RAPPORT = RACINE / "docs/analyse-explication-document/decoupage-validation-pdfs-reels.md"


def normaliser(texte: str) -> str:
    return "\n".join(ligne.rstrip() for ligne in texte.split("\n") if ligne.strip())


def valider(chemin: Path) -> list[str]:
    lignes: list[str] = []
    def ecrire(*morceaux) -> None:
        ligne = " ".join(str(m) for m in morceaux)
        lignes.append(ligne)
        print(ligne)

    ecrire("=" * 100)
    ecrire(f"PDF : {chemin.name}   ({chemin.stat().st_size:,} octets)".replace(",", " "))
    ecrire("=" * 100)

    extraction = extraire(chemin.read_bytes())
    blocs = splitter(extraction)

    ecrire(f"  pages                 : {len(extraction.pages)}")
    ecrire(f"  caracteres            : {len(extraction.texte):,}".replace(",", " "))
    ecrire(f"  signets dans le PDF   : {len(extraction.ancres)}")
    ecrire(f"  blocs apres decoupage : {len(blocs)}")
    ecrire()

    # ---- invariant 1 : aucun bloc mal localise ------------------------
    ecrire("  (1) LOCALISATION")
    absents = [b for b in blocs if not b.trouve_dans_pdf]
    doublons = [b for b in blocs if b.occurrences_libelle > 1]
    ecrire(f"      introuvables      : {len(absents)}")
    ecrire(f"      libelles dupliques: {len(doublons)}  (defaut de rendu, pas de decalage)")
    for bloc in absents + doublons:
        detail = f"page {bloc.page_debut}" if bloc.page_debut is not None else "sans page"
        ecrire(f"        {bloc.anomalie:16s} {detail:10s} {bloc.libelle!r}")
        for note in bloc.notes:
            ecrire(f"                          {note}")
    ecrire()

    # ---- invariant 2 : le texte est integralement redistribue ----------
    ecrire("  (2) INTEGRITE DU TEXTE")
    reuni = normaliser("".join(b.texte for b in blocs))
    attendu = normaliser(extraction.texte)
    if reuni == attendu:
        ecrire("      OK -- le texte des blocs restitue exactement le texte extrait")
    else:
        ecrire(f"      ECART : {len(reuni)} caracteres rendus contre {len(attendu)} attendus")
        for i, (a, b) in enumerate(zip(reuni, attendu)):
            if a != b:
                ecrire(f"      premier ecart au caractere {i} :")
                ecrire(f"        rendu  : ...{reuni[max(0, i-60):i+60]!r}")
                ecrire(f"        attendu: ...{attendu[max(0, i-60):i+60]!r}")
                break
    ecrire()

    # ---- invariant 3 : types de blocs ---------------------------------
    ecrire("  (3) TYPES DE BLOCS")
    par_type: dict[str, list] = {}
    for bloc in blocs:
        par_type.setdefault(bloc.type_bloc, []).append(bloc)
    for type_bloc, liste in par_type.items():
        ecrire(f"      {type_bloc:12s} {len(liste):3d}   ex. {liste[0].libelle[:58]!r}")
    ecrire()

    # ---- lecture --------------------------------------------------------
    ecrire("  (4) STRUCTURE LUE")
    for bloc in blocs:
        marque = "" if bloc.trouve_dans_pdf else "   <<< INTROUVABLE"
        corps = bloc.texte.strip().split("\n", 1)
        resume = (corps[1] if len(corps) > 1 else corps[0]).strip()[:58]
        page = f"p.{bloc.page_debut + 1}" if bloc.page_debut is not None else "p.?"
        ecrire(f"      {page:>5s}  {bloc.titre[:60]:60s} | {resume}{marque}")
    ecrire()
    return lignes


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    rapport: list[str] = []
    for argument in sys.argv[1:]:
        rapport += valider(Path(argument))
    RAPPORT.write_text("\n".join(rapport), encoding="utf-8")
    print(f"[-> {RAPPORT}]")
