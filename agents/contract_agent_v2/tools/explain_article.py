"""Tool d'explication d'un article du Pacte ou des Statuts.

Le tool consomme un `article_reference` déjà résolu, lit les relations de
`document_templates`, puis explique les clauses via les tools de clause. Il ne
dépend d'aucune session de génération.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.document_article_explanation_service import (
    DocumentArticleExplanationError,
    explain_document_article,
)
from agents.contract_agent_v2.tools.explain_clause import explain_clause
from agents.contract_agent_v2.tools.get_clause_content import get_clause_content
from agents.contract_agent_v2.tools.list_article_clauses import list_article_clauses

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "explain_article",
        "description": (
            "Explique un article du Pacte ou des Statuts à partir de ses "
            "clauses réellement présentes dans document_templates. Utilise "
            "resolve_article_reference puis list_article_clauses avant cette tool."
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
                "values_by_clause": {
                    "type": "object",
                    "description": "Valeurs fournies par l'utilisateur, indexées par code_clause.",
                },
                "include_clause_explanations": {
                    "type": "boolean",
                    "description": "Déclenche l'explication de chaque clause avant la synthèse.",
                    "default": True,
                },
            },
            "required": ["document_type", "article_reference"],
        },
    },
}


def _ajouter_source(
    sources: list[dict[str, Any]],
    seen: set[tuple[str, str]],
    source_type: str,
    source_id: str,
    citation: str,
) -> None:
    key = (source_type, source_id)
    if key in seen:
        return
    seen.add(key)
    sources.append(
        {
            "source_type": source_type,
            "source_id": source_id,
            "citation": citation,
        }
    )


def explain_article(
    db: Session,
    *,
    document_type: str,
    article_reference: str,
    values_by_clause: dict[str, dict[str, Any]] | None = None,
    include_clause_explanations: bool = True,
) -> dict[str, Any]:
    linked = list_article_clauses(
        db,
        document_type=document_type,
        article_reference=article_reference,
    )
    if linked["status"] == "not_found":
        return linked

    values_by_clause = values_by_clause or {}
    clause_payloads: list[dict[str, Any]] = []
    clause_errors: list[dict[str, str]] = []
    sources: list[dict[str, Any]] = []
    seen_sources: set[tuple[str, str]] = set()

    for clause_ref in linked["clauses"]:
        code_clause = clause_ref["code_clause"]
        contenu = get_clause_content(
            db,
            document_type=document_type,
            code_clause=code_clause,
        )
        if "erreur" in contenu:
            clause_errors.append({"code_clause": code_clause, "erreur": contenu["erreur"]})
            continue

        explication_clause: str | None = None
        if include_clause_explanations:
            resultat_clause = explain_clause(
                db,
                document_type=document_type,
                code_clause=code_clause,
                values=values_by_clause.get(code_clause, {}),
            )
            if "erreur" in resultat_clause:
                clause_errors.append(
                    {"code_clause": code_clause, "erreur": resultat_clause["erreur"]}
                )
            else:
                explication_clause = resultat_clause["explication"]
                for source in resultat_clause.get("sources", []):
                    _ajouter_source(
                        sources,
                        seen_sources,
                        source["source_type"],
                        source["source_id"],
                        source["citation"],
                    )

        clause_payloads.append(
            {
                "code_section": clause_ref["code_section"],
                "clause_library_id": clause_ref["clause_library_id"],
                "document_type": document_type,
                "code_clause": code_clause,
                "titre_clause": clause_ref["titre_clause"],
                "relation_type": clause_ref["relation_type"],
                "texte_clause": contenu["texte_clause"],
                "explication": explication_clause,
                "variables_requises": contenu["variables_requises"],
                "criteres_validite": contenu["criteres_validite"],
            }
        )
        _ajouter_source(
            sources,
            seen_sources,
            "contract_clauses_library",
            clause_ref["clause_library_id"],
            f"Clause « {clause_ref['titre_clause']} » ({document_type})",
        )
        for critere in contenu["criteres_validite"]:
            _ajouter_source(
                sources,
                seen_sources,
                "clause_validity_criterion",
                critere["id"],
                critere["base_legale"] or "Critère de validité",
            )

    static_payloads = [
        {
            "code_section": section["code_section"],
            "titre_affiche": section["titre_affiche"],
            "texte_statique": section["texte_statique"],
        }
        for section in linked["static_sections"]
    ]
    for section in static_payloads:
        _ajouter_source(
            sources,
            seen_sources,
            "document_templates",
            section["code_section"],
            f"Section « {section['titre_affiche'] or section['code_section']} »",
        )

    try:
        synthese = explain_document_article(
            document_type=document_type,
            article_reference=linked["article_reference"],
            article_title=linked["article_title"],
            static_sections=static_payloads,
            clauses=clause_payloads,
        )
    except DocumentArticleExplanationError as exc:
        return {
            "status": "error",
            "document_type": document_type,
            "article_reference": linked["article_reference"],
            "article_title": linked["article_title"],
            "message": f"Explication de l'article indisponible : {exc}",
            "clauses": clause_payloads,
            "static_sections": static_payloads,
            "clause_errors": clause_errors,
        }

    return {
        "status": "ok",
        "document_type": document_type,
        "article_reference": linked["article_reference"],
        "article_title": linked["article_title"],
        "header_code_section": linked["header_code_section"],
        "explication": synthese,
        "clauses": clause_payloads,
        "static_sections": static_payloads,
        "clause_errors": clause_errors,
        "sources": sources,
    }
