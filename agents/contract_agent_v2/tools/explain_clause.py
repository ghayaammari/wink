"""Tool d'explication d'une clause pour la nouvelle Contract Agent.

La resolution et la lecture du texte sont faites par les tools deterministes
precedentes. Ce module ne fait qu'un appel LLM d'explication via le service
isole `agents.contract_agent_v2.services.clause_explanation_service`. Le texte
de la clause provient toujours de la base.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.clause_explanation_service import (
    ClauseExplanationError,
    explain_clause as _explain_clause_text,
)
from agents.contract_agent_v2.tools.get_clause_content import get_clause_content

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "explain_clause",
        "description": (
            "Explique en langage clair une clause deja resolue par "
            "resolve_clause_reference. Utilise le texte exact de la clause en "
            "base et les valeurs deja saisies si elles sont fournies."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "description": "Type de document, par exemple pacte_fondateurs ou statuts.",
                },
                "code_clause": {
                    "type": "string",
                    "description": "Code technique deja resolu, jamais devine.",
                },
                "values": {
                    "type": "object",
                    "description": "Valeurs deja saisies pour les variables de la clause.",
                },
            },
            "required": ["document_type", "code_clause"],
        },
    },
}


def _sources(contenu: dict[str, Any]) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = [
        {
            "source_type": "contract_clauses_library",
            "source_id": contenu["clause_library_id"],
            "citation": f"Clause « {contenu['titre_clause']} » ({contenu['document_type']})",
        }
    ]
    for critere in contenu.get("criteres_validite", []):
        sources.append(
            {
                "source_type": "clause_validity_criterion",
                "source_id": critere["id"],
                "citation": critere["base_legale"],
            }
        )
    return sources


def explain_clause(
    db: Session,
    *,
    document_type: str,
    code_clause: str,
    values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Retourne l'explication, le contexte et les sources de la clause.

    En cas de clause introuvable ou d echec Groq, retourne une erreur
    structuree ; aucune exception de tool n'est cachee derriere une reponse
    affirmative.
    """
    contenu = get_clause_content(
        db,
        document_type=document_type,
        code_clause=code_clause,
    )
    if "erreur" in contenu:
        return contenu

    try:
        explication = _explain_clause_text(
            document_type=document_type,
            texte_clause=contenu["texte_clause"],
            variables_requises=contenu["variables_requises"],
            criteres_validite=contenu["criteres_validite"],
            valeurs=values or {},
        )
    except ClauseExplanationError as exc:
        return {"erreur": f"Explication de la clause indisponible : {exc}"}

    return {
        "document_type": document_type,
        "code_clause": code_clause,
        "titre_clause": contenu["titre_clause"],
        "explication": explication,
        "texte_clause": contenu["texte_clause"],
        "variables_requises": contenu["variables_requises"],
        "criteres_validite": contenu["criteres_validite"],
        "sources": _sources(contenu),
    }
