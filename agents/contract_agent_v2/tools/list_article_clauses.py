"""Tool listant les clauses d'un article du Pacte ou des Statuts.

Les relations proviennent de `document_templates` :
- `reference_id` pour une clause directe ;
- `variantes_candidates` pour un groupe de variants ;
- `texte_statique` pour une section sans clause.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.document_article_service import (
    est_entete_article,
    trouver_article,
)
from backend.shared.knowledge_base.models.contract_clause_library import ContractClauseLibrary
from backend.shared.knowledge_base.services.contract_clause_library_service import get_by_code

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "list_article_clauses",
        "description": (
            "Liste les clauses d'un article du document à partir de "
            "document_templates. Les clauses directes et les variantes sont "
            "retournées avec leur code, leur section et leurs variables. "
            "Aucune session ni recherche legal_texts n'est utilisée."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "document_type": {
                    "type": "string",
                    "description": "pacte_fondateurs ou statuts.",
                },
                "article_reference": {
                    "type": "string",
                    "description": "Référence technique déjà résolue, par exemple 2.",
                },
            },
            "required": ["document_type", "article_reference"],
        },
    },
}


def list_article_clauses(
    db: Session,
    *,
    document_type: str,
    article_reference: str,
) -> dict:
    group = trouver_article(
        db,
        document_type=document_type,
        article_reference=article_reference,
    )
    if group is None:
        return {
            "status": "not_found",
            "document_type": document_type,
            "article_reference": article_reference,
            "article_title": None,
            "clauses": [],
            "static_sections": [],
            "errors": [],
            "message": "Article du document introuvable ou article_reference non renseigné.",
        }

    clauses: list[dict] = []
    static_sections: list[dict] = []
    non_clause_sections: list[dict] = []
    errors: list[dict] = []

    for section in group["sections"]:
        if est_entete_article(section):
            continue

        if section.comportement_section == "texte_statique":
            static_sections.append(
                {
                    "code_section": section.code_section,
                    "ordre": section.ordre,
                    "titre_affiche": section.titre_affiche,
                    "texte_statique": section.texte_statique,
                }
            )
            continue

        if section.comportement_section == "variante_obligatoire":
            for code_clause in section.variantes_candidates or []:
                clause = get_by_code(
                    db,
                    document_type=document_type,
                    code_clause=code_clause,
                )
                if clause is None:
                    errors.append(
                        {
                            "code_section": section.code_section,
                            "code_clause": code_clause,
                            "message": "Clause candidate introuvable.",
                        }
                    )
                    continue
                clauses.append(
                    {
                        "code_section": section.code_section,
                        "ordre": section.ordre,
                        "clause_library_id": str(clause.id),
                        "code_clause": clause.code_clause,
                        "titre_clause": clause.titre_clause,
                        "relation_type": "variant",
                        "variant_group": section.code_section,
                        "variables_requises": clause.variables_requises or [],
                    }
                )
            continue

        if (
            section.reference_type == "contract_clauses_library"
            and section.reference_id is not None
        ):
            clause = db.get(ContractClauseLibrary, section.reference_id)
            if clause is None or clause.document_type != document_type:
                errors.append(
                    {
                        "code_section": section.code_section,
                        "reference_id": str(section.reference_id),
                        "message": "Référence de clause invalide.",
                    }
                )
                continue
            clauses.append(
                {
                    "code_section": section.code_section,
                    "ordre": section.ordre,
                    "clause_library_id": str(clause.id),
                    "code_clause": clause.code_clause,
                    "titre_clause": clause.titre_clause,
                    "relation_type": "direct",
                    "variant_group": None,
                    "variables_requises": clause.variables_requises or [],
                }
            )
            continue

        non_clause_sections.append(
            {
                "code_section": section.code_section,
                "ordre": section.ordre,
                "comportement_section": section.comportement_section,
                "titre_affiche": section.titre_affiche,
                "reference_type": section.reference_type,
            }
        )

    return {
        "status": "ok" if clauses else "no_clauses",
        "document_type": document_type,
        "article_reference": group["article_reference"],
        "article_title": group["article_title"],
        "header_code_section": group["header_code_section"],
        "clauses": clauses,
        "static_sections": static_sections,
        "non_clause_sections": non_clause_sections,
        "errors": errors,
        "message": (
            "Clauses du document trouvées."
            if clauses
            else "L'article ne contient aucune clause de contrat directement liée."
        ),
    }
