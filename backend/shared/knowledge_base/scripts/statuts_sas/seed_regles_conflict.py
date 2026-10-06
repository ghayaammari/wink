"""Alimente `regles_conflict` et `regles_conflict_sources`.

Service 1.1.17 — `document_audit_agent`, contrôle C-11 (INT-3).

    python -m backend.shared.knowledge_base.scripts.statuts_sas.seed_regles_conflict --dry-run
    python -m backend.shared.knowledge_base.scripts.statuts_sas.seed_regles_conflict
    python -m ... --purger        # supprime aussi les lignes en base absentes du fichier

Source : `scripts/data/statuts_sas/regles_conflict_manuel.json` (rédigé à la main,
relu par l'utilisateur ; pas de voie LLM : la liste des clés est fermée).

Même logique que `seed_obligations_documentaire.py` : AVANT toute écriture, le
script vérifie dans `legal_texts` que chaque article cité existe et que chaque
`extrait_source` figure dans son `texte_brut` ; à la moindre erreur il s'arrête
sans rien écrire. Différences voulues :
- une règle peut n'avoir AUCUNE source (principe de doctrine) : `base_legale`
  vaut alors NULL, jamais une référence inventée ;
- les clés doivent être exactement `CODES_REGLE_CONFLICT` (ni inconnue, ni
  manquante) : une règle absente du fichier ferait disparaître un choix du prompt.

`base_legale` n'est jamais saisie : calculée depuis les sources.

Dette assumée : `formater_base_legale` et `verifier_sources` sont réutilisés depuis
`seed_obligations_documentaire` (génériques sur « une liste d'éléments avec
`sources` »). À déplacer dans un module commun si un 3e seed apparaît.
"""
import argparse
import json
from pathlib import Path

from backend.shared.database import SessionLocal
from backend.shared.knowledge_base.models.regle_conflict import CODES_REGLE_CONFLICT, RegleConflict
from backend.shared.knowledge_base.models.regle_conflict_source import RegleConflictSource
from backend.shared.knowledge_base.scripts.statuts_sas.seed_obligations_documentaire import (
    formater_base_legale,
    verifier_sources,
)

FICHIER = Path(__file__).resolve().parents[1] / "data" / "statuts_sas" / "regles_conflict_manuel.json"


def lire_fichier(chemin: Path = FICHIER) -> list[dict]:
    """Lit et valide la STRUCTURE du fichier (pas les extraits : il faut la base)."""
    brut = json.loads(chemin.read_text(encoding="utf-8"))
    regles = brut.get("regles")
    if not isinstance(regles, list) or not regles:
        raise ValueError("liste 'regles' absente ou vide")
    vues: set[str] = set()
    for i, r in enumerate(regles, start=1):
        code = r.get("code_regle")
        if code not in CODES_REGLE_CONFLICT:
            raise ValueError(f"règle {i} : code_regle inconnu {code!r} (attendu : {', '.join(CODES_REGLE_CONFLICT)})")
        if code in vues:
            raise ValueError(f"règle {i} : doublon ({code!r})")
        vues.add(code)
        for cle in ("description_regle", "exemple"):
            if not isinstance(r.get(cle), str) or not r[cle].strip():
                raise ValueError(f"règle {code} : '{cle}' vide ou absent")
        sources = r.get("sources", [])
        if not isinstance(sources, list):
            raise ValueError(f"règle {code} : 'sources' doit être une liste (vide si aucun article)")
        articles: set[tuple[str, str]] = set()
        for s in sources:
            for cle in ("code_source", "article_numero", "extrait_source"):
                if not isinstance(s.get(cle), str) or not s[cle].strip():
                    raise ValueError(f"règle {code} : source sans '{cle}'")
            couple = (s["code_source"], s["article_numero"])
            if couple in articles:
                raise ValueError(f"règle {code} : article {couple[1]} cité deux fois")
            articles.add(couple)
        r.setdefault("sources", [])
    manquantes = [c for c in CODES_REGLE_CONFLICT if c not in vues]
    if manquantes:
        raise ValueError(f"règle(s) manquante(s) dans le fichier : {', '.join(manquantes)}")
    return regles


def alimenter(db, regles: list[dict], trouves: dict, purger: bool = False) -> dict:
    compteurs = {"regles_creees": 0, "regles_mises_a_jour": 0, "sources": 0, "purgees": 0}
    for r in regles:
        base_legale = formater_base_legale(r["sources"]) or None  # aucune source -> NULL
        ligne = db.query(RegleConflict).filter(RegleConflict.code_regle == r["code_regle"]).first()
        if ligne is None:
            ligne = RegleConflict(
                code_regle=r["code_regle"], description_regle=r["description_regle"],
                exemple=r["exemple"], base_legale=base_legale,
            )
            db.add(ligne)
            db.flush()
            compteurs["regles_creees"] += 1
        else:
            ligne.description_regle = r["description_regle"]
            ligne.exemple = r["exemple"]
            ligne.base_legale = base_legale
            compteurs["regles_mises_a_jour"] += 1

        existantes = {
            s.legal_text_id: s
            for s in db.query(RegleConflictSource).filter(RegleConflictSource.regle_id == ligne.id).all()
        }
        voulues = set()
        for s in r["sources"]:
            legal_text_id = trouves[(s["code_source"], s["article_numero"])].id
            voulues.add(legal_text_id)
            if legal_text_id in existantes:
                existantes[legal_text_id].extrait_source = s["extrait_source"]
            else:
                db.add(RegleConflictSource(regle_id=ligne.id, legal_text_id=legal_text_id,
                                           extrait_source=s["extrait_source"]))
            compteurs["sources"] += 1
        for legal_text_id, source in existantes.items():
            if legal_text_id not in voulues:
                db.delete(source)

    codes = {r["code_regle"] for r in regles}
    orphelines = [l for l in db.query(RegleConflict).all() if l.code_regle not in codes]
    if orphelines:
        print(f"{len(orphelines)} ligne(s) en base absente(s) du fichier :")
        for l in orphelines:
            print(f"  - {l.code_regle}")
        if purger:
            for l in orphelines:
                db.delete(l)
            compteurs["purgees"] = len(orphelines)
        else:
            print("  (conservées ; relance avec --purger pour les supprimer)")
    db.commit()
    return compteurs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="vérifie sans écrire")
    parser.add_argument("--purger", action="store_true", help="supprime les lignes absentes du fichier")
    args = parser.parse_args()

    regles = lire_fichier()
    print(f"{len(regles)} règles dans le fichier.")
    db = SessionLocal()
    try:
        trouves, erreurs, avertissements = verifier_sources(db, regles)
        for a in avertissements:
            print(f"  AVERTISSEMENT : {a}")
        if erreurs:
            print("ERREURS — rien n'a été écrit :")
            for e in erreurs:
                print(f"  - {e}")
            raise SystemExit(1)
        print("Sources vérifiées : tous les articles existent et chaque extrait figure dans son texte.")
        if args.dry_run:
            return
        print(alimenter(db, regles, trouves, purger=args.purger))
    finally:
        db.close()


if __name__ == "__main__":
    main()
