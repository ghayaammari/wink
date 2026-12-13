"""Collecte les articles qui fondent la checklist légale des statuts de SAS.

Service 1.1.17 — `document_audit_agent`, contrôle C-01 (table
`obligations_documentaire`, sources dans `obligations_documentaire_sources`).

    python -m backend.shared.knowledge_base.scripts.statuts_sas.collect_legal_texts_obligations_statuts

Collecte : Code civil 1835 et 1838 (via la section 1832-1844), Code de commerce
R224-2 (par identifiant). Pas de filtre LLM : la liste est curatée à la main
(voir scrapers/legifrance/articles_obligations_statuts.py).

Chaque article est inséré en `statut_contenu='extrait_automatique'` : une
relecture humaine (dashboard `legal_texts`) est nécessaire avant de s'en servir.
Un article déjà en base n'est PAS écrasé (il a peut-être déjà été validé) ;
`--forcer` réécrit le texte.

Un échec sur un article n'arrête pas les autres : il est listé à la fin, parce
que `consult/getArticle` (R224-2) n'a jamais été vérifié par un vrai appel.
"""
import argparse

from backend.shared.database import SessionLocal
from backend.shared.knowledge_base.services.legal_texts_service import get_legal_text, upsert_legal_text
from scrapers.legifrance.articles_obligations_statuts import (
    ARTICLES_CODE_CIVIL,
    ARTICLES_PAR_ID,
    CODE_CIVIL_SOURCE_ID,
    SECTION_CODE_CIVIL_SOCIETE,
)
from scrapers.legifrance.legifrance_client import fetch_articles_in_block, fetch_single_article_by_id

_DOMAINE = "statuts_societe"  # même domaine que le bloc L210-1 à L210-12


def _normaliser(numero: str | None) -> str:
    return (numero or "").replace(" ", "").replace(".", "").upper()


def selectionner(articles: list[dict], numero: str) -> dict | None:
    """L'article de ce numéro dans une liste issue de `fetch_articles_in_block`."""
    cible = _normaliser(numero)
    return next((a for a in articles if _normaliser(a.get("article_numero")) == cible), None)


def _ecrire(db, ref, donnees: dict, forcer: bool) -> str:
    existante = get_legal_text(db, code_source=ref.code_source, article_numero=ref.numero)
    if existante is not None and not forcer:
        return f"deja_present ({existante.statut_contenu}) — non modifie"
    if not donnees.get("texte_brut"):
        return "ERREUR texte vide"
    upsert_legal_text(
        db,
        domaine_reglementaire=_DOMAINE,
        code_source=ref.code_source,
        article_numero=ref.numero,
        texte_brut=donnees["texte_brut"],
        sous_theme=ref.sous_theme,
        forme_juridique_concernee=ref.formes,
        date_effet=donnees.get("date_effet"),
    )
    return "insere" if existante is None else "mis_a_jour"


def run(forcer: bool = False) -> int:
    echecs: list[str] = []
    db = SessionLocal()
    try:
        try:
            bloc = fetch_articles_in_block(CODE_CIVIL_SOURCE_ID, SECTION_CODE_CIVIL_SOCIETE)
        except Exception as exc:  # noqa: BLE001
            bloc = []
            echecs.append(f"bloc Code civil 1832-1844 : {exc}")
        for ref in ARTICLES_CODE_CIVIL:
            donnees = selectionner(bloc, ref.numero)
            if donnees is None:
                resultat = "ERREUR introuvable dans le bloc"
            else:
                resultat = _ecrire(db, ref, donnees, forcer)
            print(f"{ref.code_source} {ref.numero} : {resultat}")
            if resultat.startswith("ERREUR"):
                echecs.append(f"{ref.code_source} {ref.numero} : {resultat}")

        for ref in ARTICLES_PAR_ID:
            try:
                donnees = fetch_single_article_by_id(ref.legifrance_article_id)
                recu = _normaliser(donnees.get("article_numero"))
                if recu != _normaliser(ref.numero):
                    resultat = f"ERREUR numero recu {recu!r} != attendu {ref.numero!r} (mauvais identifiant)"
                else:
                    resultat = _ecrire(db, ref, donnees, forcer)
            except Exception as exc:  # noqa: BLE001
                resultat = f"ERREUR {exc}"
            print(f"{ref.code_source} {ref.numero} : {resultat}")
            if resultat.startswith("ERREUR"):
                echecs.append(f"{ref.code_source} {ref.numero} : {resultat}")
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    if echecs:
        print("\nÉCHECS :")
        for e in echecs:
            print(f"  - {e}")
        return 1
    print("\nTerminé. Relecture humaine requise (statut 'extrait_automatique').")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forcer", action="store_true", help="réécrit les articles déjà en base")
    raise SystemExit(run(parser.parse_args().forcer))
