"""Tool de résolution d'un article du Pacte ou des Statuts.

Le tool lit uniquement `document_templates`; il ne consulte ni session de
génération ni `legal_texts`.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.article_reference_resolver import (
    resolve_article_reference as _resolve_article_reference,
)

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "resolve_article_reference",
        "description": (
            "Résout le titre ou la référence d'un article du document Pacte ou "
            "Statuts dans document_templates. Retourne l'article et ses "
            "code_sections sans utiliser legal_texts ni une session."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "description": "pacte_fondateurs ou statuts.",
                },
                "query": {
                    "type": "string",
                    "description": "Question ou titre d'article formulé par l'utilisateur.",
                },
                "article_reference": {
                    "type": "string",
                    "description": "Référence technique connue, par exemple 2.",
                },
                "current_article_reference": {
                    "type": "string",
                    "description": "Référence d'article fournie par le contexte de la page.",
                },
                "article_title": {
                    "type": "string",
                    "description": "Titre explicite de l'article, si l'agent l'a déjà identifié.",
                },
            },
            "required": ["document_type"],
        },
    },
}


def resolve_article_reference(
    db: Session,
    *,
    document_type: str,
    query: str | None = None,
    article_reference: str | None = None,
    current_article_reference: str | None = None,
    article_title: str | None = None,
) -> dict:
    return _resolve_article_reference(
        db,
        document_type=document_type,
        query=query,
        article_reference=article_reference,
        current_article_reference=current_article_reference,
        article_title=article_title,
    )
