"""Service d'explication d'une clause pour le Contract Agent unifié.

Ce service est distinct de `agents/contract_agent/clause_explanation_service.py`,
qui reste réservé au flux historique du pacte. Il reçoit le texte figé de la
clause, ses critères de validité et les valeurs déjà saisies, puis produit une
explication pédagogique pour le type de document demandé.
"""
from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, Any

from agents.config.loader import get_llm_config, get_prompts

if TYPE_CHECKING:
    from groq import Groq


class ClauseExplanationError(Exception):
    """Échec de l'appel LLM ou réponse vide."""


_RATE_LIMIT_MAX_ATTEMPTS = 5
_RATE_LIMIT_BASE_DELAY_SECONDS = 3


def _get_client() -> "Groq":
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ClauseExplanationError("GROQ_API_KEY manquant dans l'environnement.")
    try:
        from groq import Groq
    except ImportError as exc:
        raise ClauseExplanationError("Le package 'groq' est requis pour expliquer une clause.") from exc
    return Groq(api_key=api_key)


def _format_valeurs(variables_requises: list[dict[str, Any]], valeurs: dict[str, Any]) -> str:
    if not valeurs:
        return "(aucune valeur saisie pour l'instant — explication générale)"

    libelles = {
        variable.get("nom"): variable.get("libelle", variable.get("nom", ""))
        for variable in variables_requises
    }
    lignes = [
        f"- {libelles.get(nom, nom)} : {valeur}"
        for nom, valeur in valeurs.items()
        if valeur not in (None, "", [], {})
    ]
    if not lignes:
        return "(aucune valeur saisie pour l'instant — explication générale)"
    return "\n".join(lignes)


def _format_criteres(criteres: list[dict[str, Any]]) -> str:
    if not criteres:
        return "(aucun critère structuré associé à cette clause)"

    lignes: list[str] = []
    for critere in criteres:
        base = critere.get("base_legale") or "non précisée"
        limite = critere.get("valeur_limite")
        detail_limite = f", limite : {limite}" if limite else ""
        lignes.append(
            f"- {critere.get('type_critere', 'critère')} : "
            f"{critere.get('description_critere', '')} "
            f"(base légale : {base}{detail_limite})"
        )
    return "\n".join(lignes)


def _libelle_document(document_type: str) -> str:
    libelles = {
        "pacte_fondateurs": "pacte de fondateurs",
        "statuts": "statuts de la société",
    }
    return libelles.get(document_type, document_type.replace("_", " "))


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


def explain_clause(
    *,
    document_type: str,
    texte_clause: str,
    variables_requises: list[dict[str, Any]] | None = None,
    criteres_validite: list[dict[str, Any]] | None = None,
    valeurs: dict[str, Any] | None = None,
) -> str:
    """Explique une clause sans la réécrire, pour Pacte ou Statuts."""
    variables_requises = variables_requises or []
    criteres_validite = criteres_validite or []
    config = get_llm_config()["contract_agent_v2"]["clause_explanation"]
    prompt_template = get_prompts()["contract_agent_v2"]["clause_explanation"]
    prompt = prompt_template.format(
        type_document=_libelle_document(document_type),
        texte_clause=texte_clause,
        valeurs_saisies=_format_valeurs(variables_requises, valeurs or {}),
        criteres_validite=_format_criteres(criteres_validite),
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
            raise ClauseExplanationError(
                f"Échec de l'appel au LLM (Groq, explication de clause) : {exc}"
            ) from exc

        texte = (response.choices[0].message.content or "").strip()
        if texte:
            return texte
        last_error = ValueError("Réponse vide du LLM.")

    raise ClauseExplanationError(
        f"Le LLM n'a pas produit d'explication après {config['max_retries']} tentatives : {last_error}"
    )
