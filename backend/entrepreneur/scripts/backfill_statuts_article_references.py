"""Backfill ciblé de `document_templates.article_reference` pour les Statuts.

Usage :
    python -m backend.entrepreneur.scripts.backfill_statuts_article_references
    python -m backend.entrepreneur.scripts.backfill_statuts_article_references --dry-run

Le script lit uniquement le squelette Statuts, ne modifie que les lignes
`document_templates` existantes et ne touche pas aux seeds ni aux sessions.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from backend.shared.database import SessionLocal
from backend.shared.knowledge_base.services.document_template_service import (
    backfill_article_references,
)

_DOCUMENT_TYPE = "statuts"
_DATA_FILE = Path(__file__).parent / "data" / "statuts_sas_document_templates.json"


def run(*, dry_run: bool = False) -> dict[str, object]:
    sections = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    db = SessionLocal()
    try:
        stats = backfill_article_references(
            db,
            document_type=_DOCUMENT_TYPE,
            sections=sections,
            dry_run=dry_run,
        )
        if stats["introuvables"]:
            raise RuntimeError(
                f"Backfill Statuts annulé : {stats['introuvables']} code_section(s) absent(s) de document_templates."
            )
        if not dry_run:
            db.commit()
        return stats
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Affiche les changements sans écrire dans la base.",
    )
    args = parser.parse_args()
    try:
        stats = run(dry_run=args.dry_run)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"Backfill Statuts échoué : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
