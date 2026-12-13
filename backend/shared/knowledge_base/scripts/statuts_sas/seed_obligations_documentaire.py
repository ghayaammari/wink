"""Alimente `obligations_documentaire` et `obligations_documentaire_sources`.

Service 1.1.17 — `document_audit_agent`, contrôle C-01.

    python -m backend.shared.knowledge_base.scripts.statuts_sas.seed_obligations_documentaire --dry-run
    python -m backend.shared.knowledge_base.scripts.statuts_sas.seed_obligations_documentaire
    python -m ... --purger        # supprime aussi les lignes en base absentes du fichier

Source : `scripts/data/statuts_sas/obligations_documentaire_manuel.json` (choisi
après comparaison avec la voie LLM : voir `compare_obligations.py`).

AVANT toute écriture, le script vérifie dans `legal_texts` que chaque article
cité existe et que chaque `extrait_source` figure dans son `texte_brut`. À la
moindre erreur il s'arrête sans rien écrire : une obligation dont la source ne se
vérifie pas n'entre jamais dans la table.

`base_legale` n'est jamais saisie : elle est calculée depuis les sources
(« C. com. L210-2 ; C. civ. 1835 ») pour ne jamais diverger d'elles.

Idempotent : clé (`document_type`, `obligation`). Relancer met à jour la
`base_legale` et les sources. Une ligne en base absente du fichier (par exemple
issue d'un ancien brouillon) est SIGNALÉE, supprimée seulement avec `--purger`
(ses sources partent avec elle, `ON DELETE CASCADE`).
"""
import argparse
import json
from pathlib import Path

from agents.ingestion.obligations_extraction_service import verifier_extrait
from backend.shared.database import SessionLocal
from backend.shared.knowledge_base.models.obligation_documentaire import ObligationDocumentaire
from backend.shared.knowledge_base.models.obligation_documentaire_source import ObligationDocumentaireSource
from backend.shared.knowledge_base.services.legal_texts_service import get_legal_text

FICHIER = (
    Path(__file__).resolve().parents[1] / "data" / "statuts_sas" / "obligations_documentaire_manuel.json"
)

_ABREVIATIONS = {"Code de commerce": "C. com.", "Code civil": "C. civ."}


def formater_base_legale(sources: list[dict]) -> str:
    """« C. com. L210-2 ; C. civ. 1835 », dans l'ordre du fichier."""
    return " ; ".join(
        f"{_ABREVIATIONS.get(s['code_source'], s['code_source'])} {s['article_numero']}" for s in sources
    )


def lire_fichier(chemin: Path = FICHIER) -> tuple[str, list[dict]]:
    """Lit et valide la STRUCTURE du fichier (pas les extraits : il faut la base)."""
    brut = json.loads(chemin.read_text(encoding="utf-8"))
    document_type = brut.get("document_type")
    if document_type != "statuts":
        raise ValueError(f"document_type invalide : {document_type!r} (attendu 'statuts')")
    obligations = brut.get("obligations")
    if not isinstance(obligations, list) or not obligations:
        raise ValueError("liste 'obligations' absente ou vide")
    vues: set[str] = set()
    for i, o in enumerate(obligations, start=1):
        phrase = o.get("obligation")
        if not isinstance(phrase, str) or not phrase.strip():
            raise ValueError(f"obligation {i} : phrase vide ou absente")
        if phrase in vues:
            raise ValueError(f"obligation {i} : doublon ({phrase!r})")
        vues.add(phrase)
        sources = o.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ValueError(f"obligation {i} : aucune source")
        articles: set[tuple[str, str]] = set()
        for s in sources:
            for cle in ("code_source", "article_numero", "extrait_source"):
                if not isinstance(s.get(cle), str) or not s[cle].strip():
                    raise ValueError(f"obligation {i} : source sans '{cle}'")
            couple = (s["code_source"], s["article_numero"])
            if couple in articles:
                raise ValueError(f"obligation {i} : article {couple[1]} cité deux fois")
            articles.add(couple)
    return document_type, obligations


def verifier_sources(db, obligations: list[dict]) -> tuple[dict, list[str], list[str]]:
    """Contre `legal_texts` : (articles trouvés par (code, numéro), erreurs, avertissements)."""
    trouves: dict[tuple[str, str], object] = {}
    erreurs: list[str] = []
    avertissements: list[str] = []
    for o in obligations:
        for s in o["sources"]:
            cle = (s["code_source"], s["article_numero"])
            if cle not in trouves:
                ligne = get_legal_text(db, code_source=cle[0], article_numero=cle[1])
                trouves[cle] = ligne
                if ligne is None:
                    erreurs.append(f"article absent de legal_texts : {cle[0]} {cle[1]}")
                elif ligne.statut_contenu != "valide_humain":
                    avertissements.append(f"{cle[0]} {cle[1]} n'est pas 'valide_humain' ({ligne.statut_contenu})")
            ligne = trouves[cle]
            if ligne is not None and not verifier_extrait(s["extrait_source"], ligne.texte_brut):
                erreurs.append(f"extrait introuvable dans {cle[0]} {cle[1]} : « {s['extrait_source'][:60]}… »")
    return trouves, erreurs, avertissements


def alimenter(db, document_type: str, obligations: list[dict], trouves: dict, purger: bool = False) -> dict:
    compteurs = {"obligations_creees": 0, "obligations_mises_a_jour": 0, "sources": 0, "purgees": 0}
    for o in obligations:
        base_legale = formater_base_legale(o["sources"])
        ligne = (
            db.query(ObligationDocumentaire)
            .filter(ObligationDocumentaire.document_type == document_type,
                    ObligationDocumentaire.obligation == o["obligation"])
            .first()
        )
        if ligne is None:
            ligne = ObligationDocumentaire(document_type=document_type, obligation=o["obligation"],
                                           base_legale=base_legale)
            db.add(ligne)
            db.flush()
            compteurs["obligations_creees"] += 1
        else:
            ligne.base_legale = base_legale
            compteurs["obligations_mises_a_jour"] += 1

        existantes = {
            s.legal_text_id: s
            for s in db.query(ObligationDocumentaireSource)
            .filter(ObligationDocumentaireSource.obligation_id == ligne.id).all()
        }
        voulues = set()
        for s in o["sources"]:
            legal_text_id = trouves[(s["code_source"], s["article_numero"])].id
            voulues.add(legal_text_id)
            if legal_text_id in existantes:
                existantes[legal_text_id].extrait_source = s["extrait_source"]
            else:
                db.add(ObligationDocumentaireSource(obligation_id=ligne.id, legal_text_id=legal_text_id,
                                                    extrait_source=s["extrait_source"]))
            compteurs["sources"] += 1
        for legal_text_id, source in existantes.items():
            if legal_text_id not in voulues:
                db.delete(source)

    phrases = {o["obligation"] for o in obligations}
    orphelines = [
        l for l in db.query(ObligationDocumentaire).filter(ObligationDocumentaire.document_type == document_type).all()
        if l.obligation not in phrases
    ]
    if orphelines:
        print(f"{len(orphelines)} ligne(s) en base absente(s) du fichier :")
        for l in orphelines:
            print(f"  - {l.obligation[:90]}")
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

    document_type, obligations = lire_fichier()
    print(f"{len(obligations)} obligations dans le fichier ('{document_type}').")
    db = SessionLocal()
    try:
        trouves, erreurs, avertissements = verifier_sources(db, obligations)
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
        print(alimenter(db, document_type, obligations, trouves, purger=args.purger))
    finally:
        db.close()


if __name__ == "__main__":
    main()
