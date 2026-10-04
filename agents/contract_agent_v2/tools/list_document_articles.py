"""Tool listant les articles disponibles d'un Pacte ou de Statuts.

Tool déterministe : elle lit les groupes d'articles de `document_templates`
et ne fait aucun appel LLM.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.document_article_service import grouper_articles

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "list_document_articles",
        "description": (
            "Liste tous les articles d'un Pacte ou de Statuts à partir de "
            "document_templates. Utilise cette tool après un article non trouvé "
            "pour proposer un choix à l'utilisateur. Ne consulte aucune session."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "description": "pacte_fondateurs ou statuts.",
                }
            },
            "required": ["document_type"],
        },
    },
}


def list_document_articles(db: Session, *, document_type: str) -> dict:
    groups = grouper_articles(db, document_type=document_type)
    if not groups:
        return {
            "status": "not_populated",
            "document_type": document_type,
            "articles": [],
            "message": (
                "Aucun article_reference n'est renseigné dans document_templates. "
                "Exécutez le backfill correspondant avant de proposer une liste."
            ),
        }

    articles = [
        {
            "article_reference": group["article_reference"],
            "article_title": group["article_title"],
            "header_code_section": group["header_code_section"],
            "section_count": len(group["sections"]),
        }
        for group in groups
    ]
    return {
        "status": "ok",
        "document_type": document_type,
        "articles": articles,
        "message": "Articles du document trouvés.",
    }
