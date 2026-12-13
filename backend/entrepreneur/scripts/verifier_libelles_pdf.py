"""Verification de la phase 1, etape 0 : les libelles attendus sont-ils
trouvables tels quels dans le PDF ?

Cette verification ne suppose RIEN du plan. Elle mesure, sur les PDF reels de
l'utilisateur, si `document_templates.titre_affiche` et
`contract_clauses_library.titre_clause` apparaissent dans le texte extrait par
pypdf, et dans quel ordre.

C'est la question qui conditionne tout le `bloc_splitter` : s'il faut une table
de correspondance, il faut le savoir avant d'ecrire, pas apres.

Aucune ecriture. Aucune connexion en lecture seule之外 : SELECT uniquement.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from pypdf import PdfReader  # noqa: E402

from backend.shared.database import SessionLocal  # noqa: E402
from backend.shared.knowledge_base.models.contract_clause_library import (  # noqa: E402
    ContractClauseLibrary,
)
from backend.shared.knowledge_base.models.document_template import (  # noqa: E402
    DocumentTemplate,
)

DOC = "pacte_fondateurs"
DOWNLOADS = Path.home() / "Downloads"
SORTIE = RACINE / "docs/analyse-explication-document/phase1-verification-libelles.txt"

L: list[str] = []


def p(*a) -> None:
    ligne = " ".join(str(x) for x in a)
    L.append(ligne)
    print(ligne)


# ---------------------------------------------------------------- base
db = SessionLocal()
DT = db.query(DocumentTemplate).filter(
    DocumentTemplate.document_type == DOC).order_by(DocumentTemplate.ordre).all()
PAR_ID = {c.id: c for c in db.query(ContractClauseLibrary).filter(
    ContractClauseLibrary.document_type == DOC).all()}
db.close()

p("=" * 100)
p("VERIFICATION ETAPE 0 -- les libelles attendus sont-ils dans le PDF ?")
p("=" * 100)
p(f"  document_type  : {DOC}")
p(f"  sections en base: {len(DT)}")
p("")

pdfs = sorted(DOWNLOADS.glob("pacte_fondateurs_*.pdf"))
if not pdfs:
    p(f"  !! aucun PDF trouve dans {DOWNLOADS}")
    raise SystemExit(1)
p(f"  {len(pdfs)} PDF(s) trouve(s) :")
for f in pdfs:
    p(f"     {f.name}   {f.stat().st_size} octets")
p("")

# La liste des libelles attendus, dans l'ordre du document.
attendus: list[tuple[str, str, str]] = []   # (code, type, libelle)
for s in DT:
    c = PAR_ID.get(s.reference_id) if s.reference_type == "contract_clauses_library" else None
    if c is not None:
        if c.titre_clause:
            attendus.append((s.code_section, "clause", c.titre_clause))
        continue
    if s.comportement_section == "variante_obligatoire":
        for vc in (s.variantes_candidates or []):
            v = PAR_ID.get(vc) if False else None
        # le groupe de variantes n'a pas de titre propre dans le PDF :
        # c'est le TITRE DE SECTION qui est imprime. On le note a part.
        if s.titre_affiche:
            attendus.append((s.code_section, "titre_variantes", s.titre_affiche))
        continue
    if s.titre_affiche:
        attendus.append((s.code_section, s.comportement_section, s.titre_affiche))

p(f"  {len(attendus)} libelles attendus (section ou clause), tries par `ordre`")
p("")

resume_global: dict[str, dict] = {}

for pdf in pdfs:
    reader = PdfReader(str(pdf))
    pages = [p.extract_text() or "" for p in reader.pages]
    texte = "\n".join(pages)
    signets = []
    try:
        for o in reader.outline:
            if not isinstance(o, list):
                signets.append((o.title, reader.get_destination_page_number(o)))
    except Exception as exc:  # noqa: BLE001
        p(f"  !! signets illisibles : {exc}")

    p("-" * 100)
    p(f"PDF : {pdf.name}")
    p("-" * 100)
    p(f"  pages         : {len(pages)}")
    p(f"  caracteres     : {len(texte)}")
    p(f"  signets        : {len(signets)}")
    for t, n in signets:
        p(f"     p.{n + 1}  {t!r}")
    p("")

    # ------------------------------------------------ recherche sequentielle
    position = 0
    trouves, manques, hors_ordre = [], [], []
    for code, typ, libelle in attendus:
        pos = texte.find(libelle, position)
        if pos < 0:
            # est-il present ELSEWHERE ? (interdit par la regle 2, mais on
            # mesure pour savoir si c'est un decalage ou une absence reelle)
            ailleurs = texte.find(libelle)
            manques.append((code, typ, libelle, ailleurs))
            continue
        if pos < position:
            hors_ordre.append((code, libelle, pos))
        trouves.append((code, typ, libelle, pos))
        position = pos + len(libelle)

    n = len(attendus)
    resume_global[pdf.name] = {"trouves": len(trouves), "manques": len(manques),
                               "n": n, "hors_ordre": len(hors_ordre)}

    p(f"  RESUETTE : {len(trouves)}/{n} trouves, {len(manques)} absents, "
      f"{len(hors_ordre)} hors ordre")
    p("")

    if manques:
        p("  ABSENTS (dans l'ordre du document) :")
        for code, typ, libelle, ailleurs in manques:
            ou = f"present a la position {ailleurs} mais pas apres le match precedent" \
                if ailleurs >= 0 else "ABSENT DU PDF EN TOUT"
            p(f"     {typ:<18} {code}")
            p(f"        libelle : {libelle!r}")
            p(f"        {ou}")
        p("")

    if hors_ordre:
        p("  HORS ORDRE :")
        for code, libelle, pos in hors_ordre:
            p(f"     {code}  {libelle!r}  (pos {pos})")
        p("")

p("=" * 100)
p("SYNTHESE")
p("=" * 100)
for nom, r in resume_global.items():
    verdict = "OK" if r["manques"] == 0 and r["hors_ordre"] == 0 else "A CORRIGER"
    p(f"  {nom}")
    p(f"     {r['trouves']}/{r['n']} trouves   {r['manques']} absents   "
      f"{r['hors_ordre']} hors ordre   ->  {verdict}")
p("")

SORTIE.write_text("\n".join(L), encoding="utf-8")
print(f"\n[-> {SORTIE}]")
