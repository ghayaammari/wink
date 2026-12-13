"""Résout un article du Pacte ou des Statuts dans `document_templates`.

La résolution repose sur `article_reference` et sur le titre des lignes
`titre_article_*`. Elle ne consulte ni `document_generation_sessions` ni
`legal_texts` et ne transforme pas une question en référence légale.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from agents.contract_agent_v2.services.document_article_service import (
    grouper_articles,
    normaliser_article_reference,
    normaliser_texte,
)

_RE_ARTICLE_NUMERO = re.compile(
    r"\barticles?\s+(?:n[°o]\s*)?(?P<reference>\d+(?:[.-]\d+)?)\b",
    re.IGNORECASE,
)
_MOTS_GENERIQUES = {
    "article",
    "ce",
    "cet",
    "cette",
    "dans",
    "de",
    "dit",
    "du",
    "elle",
    "explique",
    "expliquer",
    "la",
    "le",
    "les",
    "lui",
    "moi",
    "que",
    "quest",
    "signifie",
}


def _titre_sans_prefixe(valeur: str | None) -> str:
    normalise = normaliser_texte(valeur)
    return re.sub(r"^article\s+\S+\s+", "", normalise).strip()


def _tokens_significatifs(valeur: str | None) -> set[str]:
    return {
        token
        for token in normaliser_texte(valeur).split()
        if token not in _MOTS_GENERIQUES
    }


def _score_titre(requete: str | None, titre: str | None) -> float:
    if not requete or not titre:
        return 0.0
    requete_normalisee = normaliser_texte(requete)
    titre_normalise = _titre_sans_prefixe(titre)
    if not requete_normalisee or not titre_normalise:
        return 0.0
    if requete_normalisee == titre_normalise:
        return 1.0
    if titre_normalise in requete_normalisee or requete_normalisee in titre_normalise:
        return 0.95

    tokens_requete = _tokens_significatifs(requete)
    tokens_titre = set(titre_normalise.split())
    if not tokens_requete or not tokens_titre:
        return 0.0
    return 0.8 * len(tokens_requete & tokens_titre) / len(tokens_requete)


def _extraire_reference(query: str | None) -> str | None:
    if not query:
        return None
    match = _RE_ARTICLE_NUMERO.search(query)
    return match.group("reference") if match else None


def _candidat(group: dict[str, Any], score: float, source: str) -> dict[str, Any]:
    return {
        "article_reference": group["article_reference"],
        "article_title": group["article_title"],
        "document_type": group["sections"][0].document_type,
        "code_sections": [section.code_section for section in group["sections"]],
        "score": round(score, 4),
        "source": source,
    }


def _resultat(
    *,
    status: str,
    document_type: str,
    query: str,
    candidates: list[dict[str, Any]],
    message: str,
) -> dict[str, Any]:
    return {
        "status": status,
        "document_type": document_type,
        "query": query,
        "candidates": candidates,
        "message": message,
    }


def _exacts_par_reference(groups: list[dict[str, Any]], reference: str) -> list[dict[str, Any]]:
    normalisee = normaliser_article_reference(reference)
    return [
        group
        for group in groups
        if group["article_reference_normalisee"] == normalisee
    ]


def _resultat_reference(
    groups: list[dict[str, Any]],
    *,
    reference: str,
    document_type: str,
    query: str,
    source: str,
    limit: int,
) -> dict[str, Any] | None:
    exacts = _exacts_par_reference(groups, reference)
    if not exacts:
        return None
    if len(exacts) == 1:
        return _resultat(
            status="exact",
            document_type=document_type,
            query=query,
            candidates=[_candidat(exacts[0], 1.0, source)],
            message="Article résolu depuis sa référence.",
        )
    return _resultat(
        status="ambiguous",
        document_type=document_type,
        query=query,
        candidates=[_candidat(group, 1.0, source) for group in exacts[:limit]],
        message="Plusieurs articles partagent cette référence : confirmez le titre.",
    )


def resolve_article_reference(
    db: Session,
    *,
    document_type: str,
    query: str | None = None,
    article_reference: str | None = None,
    current_article_reference: str | None = None,
    article_title: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Résout un article du document par référence ou par titre.

    Une référence ou un titre explicite dans le message l'emporte sur le
    contexte de la page. `current_article_reference` n'est utilisé que si la
    question est générique (« cet article »).
    """
    query = (query or "").strip()
    titre_explicite = (article_title or "").strip()
    if not query and not article_reference and not current_article_reference and not titre_explicite:
        return _resultat(
            status="needs_clarification",
            document_type=document_type,
            query=query,
            candidates=[],
            message="Précisez le titre ou la référence de l'article du document.",
        )

    groups = grouper_articles(db, document_type=document_type)
    if not groups:
        return _resultat(
            status="not_populated",
            document_type=document_type,
            query=query,
            candidates=[],
            message=(
                "Aucun article_reference n'est encore renseigné dans document_templates. "
                "Exécutez les deux scripts de backfill avant d'utiliser le tool."
            ),
        )

    # 1. Référence technique explicitement fournie.
    if article_reference:
        resultat = _resultat_reference(
            groups,
            reference=article_reference,
            document_type=document_type,
            query=query,
            source="reference",
            limit=limit,
        )
        if resultat is not None:
            return resultat
        return _resultat(
            status="not_found",
            document_type=document_type,
            query=query,
            candidates=[],
            message="La référence d'article fournie n'existe pas dans ce document.",
        )

    # 2. Référence numérique explicitement présente dans la question.
    reference_query = _extraire_reference(query)
    if reference_query:
        resultat = _resultat_reference(
            groups,
            reference=reference_query,
            document_type=document_type,
            query=query,
            source="query",
            limit=limit,
        )
        if resultat is not None:
            return resultat
        return _resultat(
            status="not_found",
            document_type=document_type,
            query=query,
            candidates=[],
            message="La référence d'article demandée n'existe pas dans ce document.",
        )

    # 3. Titre explicite ou titre contenu dans la question.
    recherche_titre = titre_explicite or query
    scores = [
        (group, _score_titre(recherche_titre, group["article_title"]))
        for group in groups
    ]
    scores = [(group, score) for group, score in scores if score >= 0.65]
    scores.sort(key=lambda item: item[1], reverse=True)
    candidats = [_candidat(group, score, "title") for group, score in scores[: max(1, limit)]]

    if len(candidats) == 1 and candidats[0]["score"] >= 0.85:
        return _resultat(
            status="exact",
            document_type=document_type,
            query=query,
            candidates=candidats,
            message="Article résolu depuis son titre.",
        )
    if len(candidats) > 1:
        return _resultat(
            status="ambiguous",
            document_type=document_type,
            query=query,
            candidates=candidats,
            message="Plusieurs articles correspondent : confirmez l'article.",
        )

    # 4. Contexte de page seulement si la question est générique. Une
    # référence ou un titre explicite mais inconnu ne doit jamais retomber
    # silencieusement sur l'article actuellement ouvert.
    if current_article_reference and not _tokens_significatifs(query) and not titre_explicite:
        resultat = _resultat_reference(
            groups,
            reference=current_article_reference,
            document_type=document_type,
            query=query,
            source="context",
            limit=limit,
        )
        if resultat is not None:
            return resultat
        context_titles = [
            (group, _score_titre(current_article_reference, group["article_title"]))
            for group in groups
        ]
        context_titles = [(group, score) for group, score in context_titles if score >= 0.85]
        if len(context_titles) == 1:
            return _resultat(
                status="exact",
                document_type=document_type,
                query=query,
                candidates=[_candidat(context_titles[0][0], 1.0, "context")],
                message="Article résolu depuis le contexte de la page.",
            )

    return _resultat(
        status="not_found",
        document_type=document_type,
        query=query,
        candidates=[],
        message="Aucun article de ce document ne correspond au titre ou à la référence.",
    )
