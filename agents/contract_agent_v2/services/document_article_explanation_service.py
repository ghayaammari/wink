"""Explication d'un article du document Pacte ou Statuts.

Ce service est distinct de toute explication d'un texte du Code civil. Il ne
reçoit que les sections et clauses déjà résolues depuis `document_templates` et
`contract_clause_library`.
"""
from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, Any

from agents.config.loader import get_llm_config, get_prompts

if TYPE_CHECKING:
    from groq import Groq


class DocumentArticleExplanationError(Exception):
    """Échec de l'appel LLM ou réponse vide."""


_RATE_LIMIT_MAX_ATTEMPTS = 5
_RATE_LIMIT_BASE_DELAY_SECONDS = 3


def _get_client() -> "Groq":
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise DocumentArticleExplanationError("GROQ_API_KEY manquant dans l'environnement.")
    try:
        from groq import Groq
    except ImportError as exc:
        raise DocumentArticleExplanationError(
            "Le package 'groq' est requis pour expliquer un article du document."
        ) from exc
    return Groq(api_key=api_key)


def _libelle_document(document_type: str) -> str:
    return {
        "pacte_fondateurs": "pacte de fondateurs",
        "statuts": "statuts de la société",
    }.get(document_type, "document contractuel")


def _format_sections(
    static_sections: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
) -> str:
    blocs: list[str] = []
    for section in static_sections:
        blocs.append(
            f"- Section statique : {section.get('titre_affiche') or section.get('code_section')}\n"
            f"  Texte : {section.get('texte_statique') or '(texte indisponible)'}"
        )
    for clause in clauses:
        explication = clause.get("explication")
        bloc = (
            f"- Clause : {clause.get('titre_clause') or clause.get('code_clause')} "
            f"({clause.get('code_section')})\n"
            f"  Texte : {clause.get('texte_clause') or '(texte indisponible)'}"
        )
        if explication:
            bloc += f"\n  Explication de la clause : {explication}"
        blocs.append(bloc)
    return "\n".join(blocs) if blocs else "(aucune section ou clause disponible)"


def _create_completion_with_backoff(client: "Groq", **kwargs):
    delay = _RATE_LIMIT_BASE_DELAY_SECONDS
    for attempt in range(_RATE_LIMIT_MAX_ATTEMPTS):
        try:
            return client.chat.completions.create(**kwargs)
        except Exception as exc:
            is_rate_limit = getattr(exc, "status_code", None) == 429
            if not is_rate_limit or attempt == _RATE_LIMIT_MAX_ATTEMPTS - 1:
                raise
            time.sleep(delay)
            delay += _RATE_LIMIT_BASE_DELAY_SECONDS


def explain_document_article(
    *,
    document_type: str,
    article_reference: str,
    article_title: str | None,
    static_sections: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
) -> str:
    """Explique l'article du document sans inventer de clause ou de valeur."""
    config = get_llm_config()["contract_agent_v2"]["document_article_explanation"]
    prompt = get_prompts()["contract_agent_v2"]["document_article_explanation"].format(
        type_document=_libelle_document(document_type),
        article_reference=article_reference,
        article_title=article_title or "sans titre",
        sections=_format_sections(static_sections, clauses),
    )
    client = _get_client()
    last_error: Exception | None = None
    for _ in range(config["max_retries"]):
        try:
            response = _create_completion_with_backoff(
                client,
                model=config["model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=config["temperature"],
            )
        except Exception as exc:
            raise DocumentArticleExplanationError(
                f"Échec de l'appel au LLM (Groq, article du document) : {exc}"
            ) from exc

        texte = (response.choices[0].message.content or "").strip()
        if texte:
            return texte
        last_error = ValueError("Réponse vide du LLM.")

    raise DocumentArticleExplanationError(
        f"Le LLM n'a pas produit d'explication après {config['max_retries']} tentatives : {last_error}"
    )
