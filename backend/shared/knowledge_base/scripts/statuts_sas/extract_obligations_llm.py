"""Extrait par LLM les obligations de contenu des statuts de SAS.

Service 1.1.17 — `document_audit_agent`, contrôle C-01. Voie « LLM », à comparer
à `obligations_documentaire_manuel.json` avec `compare_obligations.py`.

    python -m backend.shared.knowledge_base.scripts.statuts_sas.extract_obligations_llm

Lit dans `legal_texts` les articles de `scrapers/legifrance/
articles_obligations_statuts.py` + L210-2, L227-5, L227-6, L227-9 (déjà en base),
appelle le LLM (Groq, config `obligations_extraction`), vérifie PAR CODE que
chaque extrait existe dans son article, et écrit
`scripts/data/statuts_sas/obligations_documentaire_llm.json`.

N'écrit RIEN en base : c'est un fichier à relire et comparer, pas une source de
vérité. Un article absent de `legal_texts` est signalé et arrête le script
(extraire sur un corpus incomplet donnerait une checklist incomplète sans le dire).
"""
import json
from datetime import date
from pathlib import Path

from agents.config.loader import get_llm_config
from agents.ingestion.legal_text_structuring_service import _create_completion_with_backoff, _get_client
from agents.ingestion.obligations_extraction_service import ArticleSource, consolider, extraire_candidats
from backend.shared.database import SessionLocal
from backend.shared.knowledge_base.services.legal_texts_service import get_legal_text

SORTIE = Path(__file__).resolve().parents[1] / "data" / "statuts_sas" / "obligations_documentaire_llm.json"

ARTICLES = [
    ("Code de commerce", "L210-2"),
    ("Code de commerce", "L227-5"),
    ("Code de commerce", "L227-6"),
    ("Code de commerce", "L227-9"),
    ("Code de commerce", "R224-2"),
    ("Code civil", "1835"),
    ("Code civil", "1838"),
]


def _appel_groq(etape: str):
    """Fabrique l'appel au modèle pour une étape de la config. Réutilise le client
    et le backoff de `legal_text_structuring_service` (privés : dette assumée,
    à factoriser en un module commun au 3e usage)."""
    config = get_llm_config()["obligations_extraction"][etape]
    client = _get_client()

    def appel(prompt: str) -> str:
        reponse = _create_completion_with_backoff(
            client,
            model=config["model"],
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=config["temperature"],
        )
        return reponse.choices[0].message.content or "{}"

    return appel, config["model"]


def _charger_articles(db) -> list[ArticleSource]:
    articles, manquants = [], []
    for code_source, numero in ARTICLES:
        ligne = get_legal_text(db, code_source=code_source, article_numero=numero)
        if ligne is None:
            manquants.append(f"{code_source} {numero}")
        else:
            articles.append(ArticleSource(code_source, numero, ligne.texte_brut))
    if manquants:
        raise SystemExit(f"Articles absents de legal_texts : {', '.join(manquants)}. Lance la collecte d'abord.")
    return articles


def _candidat_dict(c, raison: str | None = None) -> dict:
    d = {"article": f"{c.code_source} {c.article_numero}", "obligation": c.obligation,
         "extrait": c.extrait, "nature": c.nature}
    if raison:
        d["raison"] = raison
    return d


def main() -> None:
    db = SessionLocal()
    try:
        articles = _charger_articles(db)
    finally:
        db.close()

    appel_extraction, modele = _appel_groq("extraction")
    appel_consolidation, _ = _appel_groq("consolidation")

    extraction = extraire_candidats(articles, appel_extraction)
    obligations = consolider(extraction.obligatoires, appel_consolidation)

    sortie = {
        "document_type": "statuts",
        "methode": "llm",
        "modele": modele,
        "genere_le": date.today().isoformat(),
        "obligations": obligations,
        "ecartees": [_candidat_dict(c) for c in extraction.ecartees],
        "rejetees": [_candidat_dict(c, raison) for c, raison in extraction.rejetees],
    }
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"{len(obligations)} obligations consolidées, {len(extraction.ecartees)} écartées "
        f"(conditionnelles/facultatives), {len(extraction.rejetees)} rejetées (extrait introuvable)."
    )
    print(f"Écrit : {SORTIE}")


if __name__ == "__main__":
    main()
