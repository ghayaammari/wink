"""Collecte les articles qui fondent les règles de résolution de conflit entre clauses.

Service 1.1.17 — `document_audit_agent`, contrôle C-11 (table `regles_conflict`).

    python -m backend.shared.knowledge_base.scripts.statuts_sas.collect_legal_texts_regles_conflict

Collecte (liste dans `scrapers/legifrance/articles_regles_conflict.py`) :
- Code civil 1188 à 1192 : le Code civil entier est téléchargé (un appel, mis en
  cache) et les articles sont choisis par numéro : l'identifiant de la section
  « interprétation du contrat » n'est pas connu, on ne le devine pas ;
- Code civil 1194 : récupéré seul par son identifiant LEGIARTI (autre section).

Chaque article est inséré en `statut_contenu='extrait_automatique'` : une
relecture humaine est nécessaire avant de s'en servir. Un article déjà en base
n'est PAS écrasé ; `--forcer` réécrit le texte. Si tous les articles sont déjà
en base, rien n'est téléchargé (l'API limite le débit : erreur 429).

Dette assumée : `selectionner`/`_ecrire` ressemblent à ceux de
`collect_legal_texts_obligations_statuts.py`. À factoriser dans `_corpus_utils`
au 3e usage, pas avant.
"""
import argparse

from backend.shared.database import SessionLocal
from backend.shared.knowledge_base.services.legal_texts_service import get_legal_text, upsert_legal_text
from scrapers.legifrance.articles_obligations_statuts import CODE_CIVIL_SOURCE_ID
from scrapers.legifrance.articles_regles_conflict import ARTICLES_CODE_CIVIL, ARTICLES_PAR_ID
from scrapers.legifrance.legifrance_client import fetch_articles_in_text, fetch_single_article_by_id

_DOMAINE = "interpretation_contrat"
_CODE_SOURCE = "Code civil"


def _normaliser(numero: str | None) -> str:
    return (numero or "").replace(" ", "").replace(".", "").upper()


def selectionner(articles: list[dict], numero: str) -> dict | None:
    """L'article de ce numéro dans une liste issue de `fetch_articles_in_text`."""
    cible = _normaliser(numero)
    return next((a for a in articles if _normaliser(a.get("article_numero")) == cible), None)


def _ecrire(db, ref, donnees: dict, forcer: bool) -> str:
    existante = get_legal_text(db, code_source=_CODE_SOURCE, article_numero=ref.numero)
    if existante is not None and not forcer:
        return f"deja_present ({existante.statut_contenu}) — non modifie"
    if not donnees.get("texte_brut"):
        return "ERREUR texte vide"
    upsert_legal_text(
        db,
        domaine_reglementaire=_DOMAINE,
        code_source=_CODE_SOURCE,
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
        a_collecter = [
            ref for ref in ARTICLES_CODE_CIVIL
            if forcer or get_legal_text(db, code_source=_CODE_SOURCE, article_numero=ref.numero) is None
        ]
        for ref in ARTICLES_CODE_CIVIL:
            if ref not in a_collecter:
                print(f"{_CODE_SOURCE} {ref.numero} : deja_present — non modifie")
        articles: list[dict] | None = None
        if a_collecter:
            # Un seul téléchargement, et seulement s'il manque quelque chose : l'API
            # limite le débit (429), inutile de la solliciter pour rien.
            try:
                articles = fetch_articles_in_text(CODE_CIVIL_SOURCE_ID)
            except Exception as exc:  # noqa: BLE001
                echecs.append(f"Code civil (texte entier) : {exc} — aucun article collecté, relancer plus tard")
        if articles is not None:
            for ref in a_collecter:
                donnees = selectionner(articles, ref.numero)
                resultat = (
                    "ERREUR introuvable dans le Code civil" if donnees is None else _ecrire(db, ref, donnees, forcer)
                )
                print(f"{_CODE_SOURCE} {ref.numero} : {resultat}")
                if resultat.startswith("ERREUR"):
                    echecs.append(f"{_CODE_SOURCE} {ref.numero} : {resultat}")

        for ref in ARTICLES_PAR_ID:
            if not forcer and get_legal_text(db, code_source=_CODE_SOURCE, article_numero=ref.numero) is not None:
                print(f"{_CODE_SOURCE} {ref.numero} : deja_present — non modifie")
                continue
            try:
                donnees = fetch_single_article_by_id(ref.legifrance_article_id)
                recu = _normaliser(donnees.get("article_numero"))
                if recu != _normaliser(ref.numero):
                    resultat = f"ERREUR numero recu {recu!r} != attendu {ref.numero!r} (mauvais identifiant)"
                else:
                    resultat = _ecrire(db, ref, donnees, forcer)
            except Exception as exc:  # noqa: BLE001
                resultat = f"ERREUR {exc}"
            print(f"{_CODE_SOURCE} {ref.numero} : {resultat}")
            if resultat.startswith("ERREUR"):
                echecs.append(f"{_CODE_SOURCE} {ref.numero} : {resultat}")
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
