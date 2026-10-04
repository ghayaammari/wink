"""Tool deterministe pour lire le contenu d'une clause depuis la base.

Elle ne redacte rien et n'appelle pas le LLM. Elle fournit au futur
`ContractAgent` le texte exact, les variables et les criteres de validite
associes a une clause.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.shared.knowledge_base.services.clause_validity_criteria_service import (
    list_for_clause,
)
from backend.shared.knowledge_base.services.contract_clause_library_service import get_by_code

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_clause_content",
        "description": (
            "Recupere le texte reel d'une clause, ses variables et ses criteres "
            "de validite dans la base. A utiliser apres resolve_clause_reference "
            "pour preparer une explication ou une analyse de coherence."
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
                    "description": "Code technique deja resolu, jamais devine par le LLM.",
                },
            },
            "required": ["document_type", "code_clause"],
        },
    },
}


def get_clause_content(db: Session, *, document_type: str, code_clause: str) -> dict:
    """Retourne le contenu DB de la clause ou une erreur explicite."""
    clause = get_by_code(db, document_type=document_type, code_clause=code_clause)
    if clause is None:
        return {
            "erreur": (
                f"Clause '{code_clause}' introuvable pour le document "
                f"'{document_type}'."
            )
        }

    criteres = list_for_clause(db, clause_library_id=clause.id)
    return {
        "clause_library_id": str(clause.id),
        "document_type": clause.document_type,
        "code_clause": clause.code_clause,
        "titre_clause": clause.titre_clause,
        "description_clause": clause.description_clause,
        "texte_clause": clause.texte_clause,
        "variables_requises": clause.variables_requises or [],
        "criteres_validite": [
            {
                "id": str(critere.id),
                "type_critere": critere.type_critere,
                "description_critere": critere.description_critere,
                "base_legale": critere.base_legale,
                "valeur_limite": critere.valeur_limite,
            }
            for critere in criteres
        ],
        "source_modele": clause.source_modele,
        "verifie_par_professionnel": clause.verifie_par_professionnel,
        "statut_contenu": clause.statut_contenu,
    }
