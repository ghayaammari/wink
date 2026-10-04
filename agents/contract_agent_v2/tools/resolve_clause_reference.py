"""Tool de resolution d'une reference de clause pour ContractAgent.

La tool est deterministe : elle appelle le resolver de service et ne fait
jamais appel au LLM. Le code de clause du contexte de page est prioritaire ;
une ambiguïté est renvoyée telle quelle pour demander une confirmation.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.clause_reference_resolver import (
    resolve_clause_reference as _resolve_clause_reference,
)

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "resolve_clause_reference",
        "description": (
            "Resout un nom de clause ou un code technique vers la clause exacte "
            "du document. Utilise le code de contexte s'il est fourni, puis le "
            "code, le titre et enfin une correspondance textuelle. Ne devine "
            "jamais un code en cas d'ambiguïte."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "description": "Type de document, par exemple pacte_fondateurs ou statuts.",
                },
                "query": {
                    "type": "string",
                    "description": "Nom ou code de clause mentioned par l'utilisateur.",
                },
                "current_clause_code": {
                    "type": "string",
                    "description": "Code technique fourni par l'éditeur pour la clause courante.",
                },
                "selected_text": {
                    "type": "string",
                    "description": "Texte éventuellement sélectionné par l'utilisateur.",
                },
            },
            "required": ["document_type"],
        },
    },
}


def resolve_clause_reference(
    db: Session,
    *,
    document_type: str,
    query: str | None = None,
    current_clause_code: str | None = None,
    selected_text: str | None = None,
) -> dict:
    """Retourne un statut et les candidats de clause, sans modifier la base."""
    return _resolve_clause_reference(
        db,
        document_type=document_type,
        query=query,
        current_clause_code=current_clause_code,
        selected_text=selected_text,
    )
