"""Mise a jour ciblee de la base pour les 9 corrections du 27/09/2026.

Pourquoi un script cible plutot qu'un reseed (`seed_pacte_fondateurs_v2.py`) :
le reseed appelait `_compute_embeddings()` (l. 241) avec le modele local
BAAI/bge-m3 sur les 61 clauses + 55 sections. C'est le poste le plus lourd du
seed, et il n'a AUCUN rapport avec des corrections de `titre_affiche` et de
`valeur_limite` -- les embeddings portent sur `description_clause` et
`texte_clause`, que nous n'avons pas touches.

Ce script :
- lit l'etat AVANT dans la base, et l'ecrit dans le rapport ;
- applique uniquement les lignes concernees ;
- verifie APRES, et echoue bruyamment si l'ecart est inattendu.

Usage :  cd backend  &&  python -m entrepreneur.scripts.maj_corrections_pacte_20260927
ou    python -m venv/Scripts/python.exe backend/entrepreneur/scripts/maj_corrections_pacte_20260927.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from backend.shared.database import SessionLocal  # noqa: E402
from backend.entrepreneur.models.document import Document  # noqa: E402
from backend.entrepreneur.models.document_version import DocumentVersion  # noqa: E402
from backend.shared.knowledge_base.models.contract_clause_library import (  # noqa: E402
    ContractClauseLibrary,
)
from backend.shared.knowledge_base.models.clause_validity_criteria import (  # noqa: E402
    ClauseValidityCriterion,
)
from backend.shared.knowledge_base.models.document_template import DocumentTemplate  # noqa: E402

DATA = RACINE / "backend/entrepreneur/scripts/data"
DOC = "pacte_fondateurs"
# correction B5 : le mot "anniversaire" etait double dans la phrase, parce que
# le libelle du placeholder le portait deja ("(Xème anniversaire) anniversaire").
# On deplace la particule "ème" dans le texte pour qu'une valeur numerique
# s'insere entre les parentheses.
REMPLACEMENTS_TEXTE = (
    ("(Xème anniversaire -- rappel) anniversaire", "(X)ème anniversaire de rappel"),
    ("(Xème anniversaire) anniversaire", "(X)ème anniversaire"),
)
L: list[str] = []


def p(*a):
    ligne = " ".join(str(x) for x in a)
    L.append(ligne)
    print(ligne)


def v(*a):
    p(*a)
    L.append("")


# ---------------------------------------------------------------- donnees
sq = json.loads((DATA / "pacte_fondateurs_document_templates_v2.json").read_text(encoding="utf-8"))
cl = json.loads((DATA / "pacte_fondateurs_bpifrance_clauses_v2.json").read_text(encoding="utf-8"))
cr = json.loads((DATA / "pacte_fondateurs_validity_criteria_v2.json").read_text(encoding="utf-8"))

sections_attendues = {s["code_section"]: s for s in sq}
clauses_attendues = {c["code_clause"]: c for c in cl}

# couples (code_clause, type_critere) -> valeur_limite attendue
criteres_attendus = {(c["code_clause"], c["type_critere"]): c["valeur_limite"] for c in cr}

p("=" * 78)
p("MAJ CIBLEE -- 9 corrections du 27/09/2026 (doc %s)" % DOC)
p("=" * 78)
v(f"  {len(sq)} sections, {len(cl)} clauses, {len(cr)} criteres lus depuis les graines JSON")
v("  Mode DRY-RUN : ajouter --ecrire pour appliquer reellement." if "--ecrire" not in sys.argv
  else "  Mode REEL : les modifications seront committees.")

ECRIRE = "--ecrire" in sys.argv

db = SessionLocal()
try:
    v("=" * 78)
    v("1. document_templates -- titres des sections")
    v("=" * 78)
    lignes_t = db.query(DocumentTemplate).filter(DocumentTemplate.document_type == DOC).all()
    p(f"  {len(lignes_t)} lignes en base")
    maj_t = 0
    for row in lignes_t:
        attendu = sections_attendues.get(row.code_section)
        if attendu is None:
            p(f"  {'':<4} {row.code_section} : ABSENT du squelette JSON, ignore")
            continue
        nouveau = attendu.get("titre_affiche")
        if nouveau == row.titre_affiche:
            continue
        p(f"  {'->' if ECRIRE else '..'} {row.code_section}")
        p(f"       avant : {row.titre_affiche!r}")
        p(f"       apres : {nouveau!r}")
        if ECRIRE:
            row.titre_affiche = nouveau
        maj_t += 1
    v(f"  {maj_t} titre(s) a modifier")

    v("=" * 78)
    v("2. contract_clauses_library -- types et libelles de variables")
    v("=" * 78)
    lignes_c = db.query(ContractClauseLibrary).filter(
        ContractClauseLibrary.document_type == DOC
    ).all()
    p(f"  {len(lignes_c)} lignes en base")
    maj_c = 0
    for row in lignes_c:
        attendu = clauses_attendues.get(row.code_clause)
        if attendu is None:
            continue
        # `variables_requises` est stocke en JSONB comme LISTE de dicts
        # (malgre la Mappee[dict] du modele) -- verifie sur les donnees reelles.
        courantes = list(row.variables_requises or [])
        base = {v2["nom"]: v2 for v2 in courantes if isinstance(v2, dict) and "nom" in v2}
        nouvelles = {v2["nom"]: v2 for v2 in (attendu.get("variables_requises") or [])}
        touche = False
        for nom, v2 in nouvelles.items():
            if nom not in base or base[nom] == v2:
                continue
            diffs = {k: (base[nom].get(k), v2.get(k)) for k in set(base[nom]) | set(v2)
                     if base[nom].get(k) != v2.get(k)}
            p(f"  {'->' if ECRIRE else '..'} {row.code_clause}.{nom}")
            for k, (a, b) in diffs.items():
                p(f"       {k:22} {a!r}  ->  {b!r}")
            if ECRIRE:
                base[nom] = v2
            maj_c += 1
            touche = True
        if ECRIRE and touche:
            # re-serialise en conservant l'ORDRE d'origine des variables
            row.variables_requises = [base.get(v2["nom"], v2) for v2 in courantes]

        # texte_clause : les corrections de libelles "X"/"Y" et le texte sont
        # INDISSOCIABLES -- un libelle pose sans son placeholder correspondant
        # dans le texte fait echouer la substitution SILENCIEUSEMENT (le moteur
        # fait .replace() sans erreur si le placeholder est absent).
        #
        # On synchronise donc le texte ENTIER depuis la graine JSON plutot que
        # de rejouer des remplacements par motif : un remplacement non
        # idempotent (applique deux fois, ou sur un texte deja corrige) laisse
        # la base et la graine diverger, et l'ecart n'apparait qu'a la
        # verification. La graine est la source de verite.
        nouveau_texte = attendu.get("texte_clause")
        if nouveau_texte and nouveau_texte != row.texte_clause:
            p(f"  {'->' if ECRIRE else '..'} {row.code_clause}  [texte_clause] "
              f"synchronise depuis la graine (longueur {len(row.texte_clause)}"
              f" -> {len(nouveau_texte)})")
            for avant, apres in REMPLACEMENTS_TEXTE:
                if avant in row.texte_clause or apres in row.texte_clause:
                    p(f"       contient : {avant!r} -> {apres!r}")
            if ECRIRE:
                row.texte_clause = nouveau_texte
                maj_c += 1
    v(f"  {maj_c} variable(s) a modifier")

    v("=" * 78)
    v("3. clause_validity_criteria -- valeur_limite du critere de duree")
    v("=" * 78)
    maj_k = 0
    for (code, type_c), limite in criteres_attendus.items():
        clause = db.query(ContractClauseLibrary).filter(
            ContractClauseLibrary.document_type == DOC,
            ContractClauseLibrary.code_clause == code,
        ).first()
        if clause is None:
            p(f"  {'':<4} {code} : clause introuvable en base, IGNOREE")
            continue
        row = db.query(ClauseValidityCriterion).filter(
            ClauseValidityCriterion.clause_library_id == clause.id,
            ClauseValidityCriterion.type_critere == type_c,
        ).first()
        if row is None:
            p(f"  {'':<4} {code}/{type_c} : critere absent en base, IGNORE "
              f"(pourrait venir d'un autre critere du meme type)")
            continue
        if row.valeur_limite == limite:
            continue
        p(f"  {'->' if ECRIRE else '..'} {code}/{type_c}")
        p(f"       avant : {json.dumps(row.valeur_limite, ensure_ascii=False)}")
        p(f"       apres : {json.dumps(limite, ensure_ascii=False)}")
        p(f"       statut_contenu actuel : {row.statut_contenu}  (INCHANGE par cette MAJ)")
        if ECRIRE:
            row.valeur_limite = limite
        maj_k += 1
    v(f"  {maj_k} critere(s) a modifier")

    if not ECRIRE:
        v("=" * 78)
        v("TOTAL PREVU : %d titre(s), %d variable(s), %d critere(s)"
          % (maj_t, maj_c, maj_k))
        v("Relancer avec --ecrire pour appliquer.")
        v("=" * 78)
    else:
        db.commit()
        v("=" * 78)
        v("VERIFYE APRES COMMIT")
        v("=" * 78)
        ecarts = 0
        for row in db.query(DocumentTemplate).filter(DocumentTemplate.document_type == DOC).all():
            a = sections_attendues.get(row.code_section)
            if a and row.titre_affiche != a.get("titre_affiche"):
                ecarts += 1
                p(f"  ECART template {row.code_section}")
        for row in db.query(ContractClauseLibrary).filter(
            ContractClauseLibrary.document_type == DOC
        ).all():
            a = clauses_attendues.get(row.code_clause)
            if not a:
                continue
            nouvelles = {v2["nom"]: v2 for v2 in (a.get("variables_requises") or [])}
            courantes = {v2["nom"]: v2 for v2 in (row.variables_requises or [])
                         if isinstance(v2, dict) and "nom" in v2}
            for nom, v2 in nouvelles.items():
                if nom in courantes and courantes[nom] != v2:
                    ecarts += 1
                    p(f"  ECART variable {row.code_clause}.{nom}")
            # texte_clause : les 2 corrections sont indissociables, on compare
            # le texte ENTIER plutot que de rejouer les remplacements.
            if a.get("texte_clause") and a["texte_clause"] != row.texte_clause:
                ecarts += 1
                p(f"  ECART texte_clause {row.code_clause}")
        # les criteres, ECARTS de la meme facon
        for (code, type_c), limite in criteres_attendus.items():
            clause = db.query(ContractClauseLibrary).filter(
                ContractClauseLibrary.document_type == DOC,
                ContractClauseLibrary.code_clause == code,
            ).first()
            if clause is None:
                continue
            row = db.query(ClauseValidityCriterion).filter(
                ClauseValidityCriterion.clause_library_id == clause.id,
                ClauseValidityCriterion.type_critere == type_c,
            ).first()
            if row is None:
                ecarts += 1
                p(f"  ECART critere ABSENT {code}/{type_c}")
            elif row.valeur_limite != limite:
                ecarts += 1
                p(f"  ECART critere {code}/{type_c} : {row.valeur_limite} != {limite}")
        p(f"  {ecarts} ecart(s) entre la base et les graines JSON")
        v("  VERDICT : " + ("conforme" if ecarts == 0 else "DIVERGENCE -- ne pas valider"))
finally:
    db.close()

if not ECRIRE:
    (RACINE / "_maj_pacte_dryrun.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n[dry-run -> _maj_pacte_dryrun.txt]")
else:
    (RACINE / "_maj_pacte_appliquee.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n[applique -> _maj_pacte_appliquee.txt]")
