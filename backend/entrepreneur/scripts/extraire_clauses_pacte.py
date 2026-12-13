"""Extraction de reference : TOUTES les clauses du pacte, texte integral + variables.

Pourquoi ce script existe
-------------------------
`pacte-variables-par-clause.txt` (rapport du 27/09) ne/listait que les clauses
atteignables via `document_templates.reference_id`. Or les 22 clauses les plus
riches du pacte (inalienabilite x4, preemption x11, sortie forcee x3, retrait x2,
regle de majorite x2) ne sont PAS des sections : elles sont listees dans
`document_templates.variantes_candidates`, qui contient des CODES DE CLAUSE et
non des codes de section (voir document_generation_service.py l.665 :
`ContractClauseLibrary.code_clause.in_(section.variantes_candidates or [])`).
Le rapport initial les oubliait donc entierement -- 22 clauses sur 61.

Ce script resout les DEUX niveaux de variantes :
- niveau 1 : `document_templates.variantes_candidates` (section `variante_obligatoire`)
- niveau 2 : `contract_clauses_library.sous_variantes_candidates`

et verifie, pour chaque variable, que son placeholder `({libelle})` existe
REELLEMENT dans `texte_clause` -- parce que le moteur fait un `.replace()`
silencieux : un placeholder absent = une valeur saisie qui disparait du PDF
sans aucun message. Le seuil de recherche est 200 caracteres (et non 90) car
certains libelles font plus de 140 caracteres.

Usage :  cd backend  &&  python -m venv/Scripts/python.exe
        entrepreneur/scripts/extraire_clauses_pacte.py
Sortie : docs/analyse-explication-document/pacte-clauses-texte-integral.txt
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# backend/entrepreneur/scripts/extraire_clauses_pacte.py
#   parents[0] = backend/entrepreneur/scripts
#   parents[1] = backend/entrepreneur
#   parents[2] = backend
#   parents[3] = racine du depot  <- le `backend.` des imports commence ici
RACINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RACINE))

from backend.shared.database import SessionLocal  # noqa: E402
from backend.shared.knowledge_base.models.clause_validity_criteria import (  # noqa: E402
    ClauseValidityCriterion,
)
from backend.shared.knowledge_base.models.contract_clause_library import (  # noqa: E402
    ContractClauseLibrary,
)
from backend.shared.knowledge_base.models.document_template import (  # noqa: E402
    DocumentTemplate,
)

DOC = "pacte_fondateurs"
SORTIE = RACINE / "docs/analyse-explication-document/pacte-clauses-texte-integral.txt"
LONGUEUR_LIBELLE_MAX = 200

L: list[str] = []


def p(*a) -> None:
    L.append(" ".join(str(x) for x in a))


def nature_de(v: dict) -> str:
    typ = v["type"]
    if typ.startswith("auto_"):
        return "AUTO -- remplie seule, jamais saisie"
    if typ == "reference_croisee":
        return "RESOLUE -- reprise d'une autre section deja validee"
    if typ == "choix":
        return "SAISIE -- dans une liste fermee"
    return "SAISIE"


def dump_clause(c, pref: str = "") -> None:
    """Ecrit le texte exact puis le detail de chaque variable."""
    p("")
    p(f"{pref}>>>>>>>>>> CLAUSE {c.code_clause} -- {c.titre_clause}  [{c.source_modele}]")
    p("")
    p(f"{pref}----- TEXTE EXACT -----")
    for ln in (c.texte_clause or "(vide)").splitlines():
        p(f"{pref}{ln}")
    p(f"{pref}----- FIN -----")
    p("")

    txt = c.texte_clause or ""
    # le moteur remplace literally "({libelle})" : on cherche le libelle entier
    presents = {v["nom"]: f"({v.get('libelle') or ''})" in txt
                for v in (c.variables_requises or [])}
    # {nom} injectes par le gabarit valeurs_par_choix d'une AUTRE variable
    injectes: set[str] = set()
    for autre in (c.variables_requises or []):
        vpc = autre.get("valeurs_par_choix") or {}
        injectes |= set(re.findall(r"\{(\w+)\}", json.dumps(vpc, ensure_ascii=False)))

    vs = c.variables_requises or []
    p(f"{pref}VARIABLES ({len(vs)})")
    for v in vs:
        nom, typ = v["nom"], v["type"]
        lib = str(v.get("libelle") or "")
        nat = nature_de(v)
        dep = v.get("depend_de_variable")
        if dep:
            nat += f"  |  CONDITIONNELLE: seulement si {dep} in {v.get('depend_de_valeurs')}"
        if presents[nom]:
            n = txt.count(f"({lib})")
            where = f"placeholder TROUVE ({n} occurrence(s) -- meme valeur injectee partout)"
        elif nom in injectes:
            where = "injecte par valeurs_par_choix d'une autre variable (voulu, pas de placeholder)"
        else:
            where = "!!! PLACEHOLDER ABSENT -- LA VALEUR SERA PERDUE !!!"
        p("")
        p(f"{pref}  * {nom}")
        p(f"{pref}      type={typ}  libelle={lib!r}")
        p(f"{pref}      nature={nat}")
        p(f"{pref}      texte: {where}")
        if lib and len(lib) > 120:
            p(f"{pref}      !! libelle de {len(lib)} caracteres -- trop long pour un libelle de formulaire")
        for key in ("unite", "valeur_defaut", "obligatoire", "min", "max",
                    "aide", "exemple", "valeurs_possibles"):
            if v.get(key) not in (None, "", [], {}):
                val = v[key]
                p(f"{pref}      {key} = "
                  + (repr(val) if isinstance(val, str) else json.dumps(val, ensure_ascii=False)))
        if v.get("valeurs_par_choix"):
            p(f"{pref}      valeurs_par_choix = "
              f"{json.dumps(v['valeurs_par_choix'], ensure_ascii=False)}")

    ks = crit.get(c.code_clause, [])
    p("")
    p(f"{pref}CRITERES DE VALIDITE : " + (", ".join(k.type_critere for k in ks) or "AUCUN"))
    for k in ks:
        p(f"{pref}      {k.type_critere}  valeur_limite="
          f"{json.dumps(k.valeur_limite, ensure_ascii=False)}  statut={k.statut_contenu}")
        p(f"{pref}      base_legale = {k.base_legale}")


# ------------------------------------------------------------------ donnees
db = SessionLocal()
_toutes = db.query(ContractClauseLibrary).filter(
    ContractClauseLibrary.document_type == DOC).all()
# DEUX index, ils ne sont pas interchangeables :
#   PAR_ID  -> `document_templates.reference_id` est un UUID (colonne `id`)
#   PAR_CODE-> `variantes_candidates` et `sous_variantes_candidates` contiennent
#              des CODES DE CLAUSE, pas des UUID. Utiliser le mauvais index donne
#              silencieusement 0 clause pour les 39 sections rattachees.
CL = {c.code_clause: c for c in _toutes}
PAR_ID = {c.id: c for c in _toutes}
DT = db.query(DocumentTemplate).filter(
    DocumentTemplate.document_type == DOC).order_by(DocumentTemplate.ordre).all()
crit: dict[str, list] = {}
for c in _toutes:
    for k in db.query(ClauseValidityCriterion).filter(
            ClauseValidityCriterion.clause_library_id == c.id).all():
        crit.setdefault(c.code_clause, []).append(k)
db.close()

p("=" * 100)
p(f"EXTRAITEUR DE REFERENCE -- {DOC}")
p("=" * 100)
p("")
p(f"  {len(DT)} sections de document, {len(CL)} clauses en bibliotheque")
p("  Chaque variante de 1er niveau ET de 2nd niveau est resolue et dendue integralement.")
p("  Pour chaque variable : type, libelle, nature, et VERIFICATION du placeholder.")
p("")

# regroupement par article
ART: dict[str, dict] = {}
cur = "0"
for s in DT:
    if s.code_section.startswith("titre_article_"):
        cur = s.code_section[len("titre_article_"):]
        ART.setdefault(cur, {"t": s.titre_affiche, "s": []})
    elif cur != "0":
        ART.setdefault(cur, {"t": "", "s": []})["s"].append(s)

formes: list[str] = []
manquants: list[str] = []

for num in sorted(ART, key=lambda x: (0 if x == "0" else int(x) if x.isdigit() else 99)):
    a = ART[num]
    p("")
    p("#" * 100)
    p(f"ARTICLE {num} :: {a['t']}")
    p("#" * 100)
    for s in a["s"]:
        p("")
        p("=" * 100)
        meta = [f"ordre={s.ordre}", f"SECTION {s.code_section}",
                f"comportement={s.comportement_section}"]
        if s.obligatoire is False:
            meta.append("obligatoire=non")
        if s.necessite_investisseurs:
            meta.append("investisseurs=oui")
        if s.necessite_absence_investisseurs:
            meta.append("ABSENCE_investisseurs=oui")
        if s.depend_de_section:
            meta.append(f"depend_de_section={s.depend_de_section}")
        if s.depend_de_variantes:
            meta.append(f"depend_de_variantes="
                        f"{json.dumps(s.depend_de_variantes, ensure_ascii=False)}")
        p("  |  ".join(meta))
        p(f"  TITRE : {s.titre_affiche!r}")
        p("=" * 100)

        if s.comportement_section == "variante_obligatoire":
            vc = s.variantes_candidates or []
            total = 0
            for code in vc:
                c = CL.get(code)
                if not c:
                    p(f"  !! VARIANTE INTROUVABLE EN BIBLIOTHEQUE : {code}")
                    continue
                sub = c.sous_variantes_candidates or []
                if sub:
                    total += len(sub)
                    p("")
                    p(f"  ~~~~~~~~~ VARIANTE DE 1er NIVEAU {code} "
                      f"-- {len(sub)} formes au choix")
                    for sc in sub:
                        s2 = CL.get(sc)
                        if s2:
                            formes.append(sc)
                            dump_clause(s2, pref="    ")
                        else:
                            p(f"    !! SOUS-VARIANTE INTROUVABLE : {sc}")
                else:
                    total += 1
                    formes.append(code)
                    dump_clause(c, pref="  ")
            p("")
            p(f"  >>> {len(vc)} variante(s) de 1er niveau = {total} formes applicables")
            continue

        c = PAR_ID.get(s.reference_id) if s.reference_type == "contract_clauses_library" else None
        if c is None:
            p(f"[BLOC SANS VARIABLE -- {s.comportement_section}]")
            for ln in (s.texte_statique or "(vide)").splitlines():
                p(ln)
            continue
        if c.sous_variantes_candidates:
            p(f"SOUS-VARIANTES de {c.code_clause} : "
              f"{len(c.sous_variantes_candidates)}")
            for code in c.sous_variantes_candidates:
                s2 = CL.get(code)
                if s2:
                    formes.append(code)
                    dump_clause(s2, pref="  ")
        else:
            formes.append(c.code_clause)
            dump_clause(c)

for x in L:
    if "PLACEHOLDER ABSENT" in x:
        manquants.append(x.strip())

p("")
p("=" * 100)
p("SYNTHESE")
p("=" * 100)
p(f"  formes de clause dumpees : {len(formes)}")
p(f"  variables SANS placeholder reel : {len(manquants)}")
p(f"  clauses de la bibliotheque covered : "
  f"{len({f for f in formes})} / {len(CL)}")
p("=" * 100)

SORTIE.write_text("\n".join(L), encoding="utf-8")
print(f"-> {SORTIE}")
print(f"   {len(L)} lignes, {SORTIE.stat().st_size} octets")
print(f"   formes de clause dumpees            : {len(formes)}")
print(f"   clauses couvertes                   : {len(set(formes))} / {len(CL)}")
print(f"   variables SANS placeholder reel     : {len(manquants)}")
