"""Resolution deterministe d'une clause a partir d'un code ou d'un nom humain.

Ce service ne fait aucun appel LLM. Il ne devine jamais un `code_clause` :
il renvoie soit une correspondance exacte, soit plusieurs candidats a
confirmer, soit aucune correspondance. Le choix final appartient a
`ContractAgent` qui pourra poser une question de clarification.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy.orm import Session

from backend.shared.knowledge_base.models.contract_clause_library import ContractClauseLibrary
from backend.shared.knowledge_base.services.contract_clause_library_service import get_by_code

# En dessous de ce score, une correspondance est trop faible pour etre
# presentee comme une suggestion. Le score n'autorise jamais une execution
# automatique : seul un resultat `exact` est considéré comme resolu.
_SCORE_MIN_CANDIDAT = 0.45
_SCORE_EXACT = 0.85

# Mots de formulations qui ne doivent pas peser dans la comparaison d'un nom
# de clause. La comparaison exacte du titre reste prioritaire.
_MOTS_VIDES = {
    "a",
    "au",
    "aux",
    "avec",
    "cette",
    "ces",
    "clause",
    "comment",
    "dans",
    "de",
    "du",
    "elle",
    "elles",
    "en",
    "explique",
    "expliquer",
    "il",
    "je",
    "la",
    "le",
    "les",
    "moi",
    "ou",
    "pour",
    "que",
    "quel",
    "quelle",
    "quelles",
    "quoi",
    "s",
    "sur",
    "the",
    "this",
    "une",
    "un",
}


def _normaliser_texte(valeur: str | None) -> str:
    """Minuscules sans accents, ponctuation reduite a des espaces."""
    if not valeur:
        return ""
    decompose = unicodedata.normalize("NFKD", valeur)
    sans_accents = "".join(caractere for caractere in decompose if not unicodedata.combining(caractere))
    return re.sub(r"[^a-z0-9]+", " ", sans_accents.casefold()).strip()


def _tokens_significatifs(valeur: str | None) -> set[str]:
    normalise = _normaliser_texte(valeur)
    tokens = {token for token in normalise.split() if token and token not in _MOTS_VIDES}
    # Accepte les singular/plural usuels ("cession libre" / "cessions libres")
    # sans multiplier les alias manuels dans la base.
    for token in tuple(tokens):
        if len(token) > 3 and token.endswith("s"):
            tokens.add(token[:-1])
    return tokens


def _reference_is_generic(query: str | None) -> bool:
    """Vrai si la question ne nomme aucune clause precise."""
    return not _tokens_significatifs(query)


def _couverture_tokens(requete: set[str], texte: str | None) -> float:
    if not requete:
        return 0.0
    tokens_texte = _tokens_significatifs(texte)
    if not tokens_texte:
        return 0.0
    return len(requete & tokens_texte) / len(requete)


def _score_clause(
    *,
    requete: str,
    clause: ContractClauseLibrary,
    selected_text: str | None = None,
) -> float:
    """Score heuristique 0..1, explicable et sans appel externe."""
    requete_norm = _normaliser_texte(requete)
    if not requete_norm:
        return 0.0

    code_norm = _normaliser_texte(clause.code_clause)
    titre_norm = _normaliser_texte(clause.titre_clause)

    if requete_norm == code_norm or (code_norm and code_norm in requete_norm):
        return 0.99
    if titre_norm and titre_norm == requete_norm:
        return 1.0
    if titre_norm and titre_norm in requete_norm:
        return 0.97

    ratio_titre = SequenceMatcher(None, requete_norm, titre_norm).ratio() if titre_norm else 0.0
    couverture_titre = _couverture_tokens(_tokens_significatifs(requete), clause.titre_clause)
    couverture_description = _couverture_tokens(_tokens_significatifs(requete), clause.description_clause)
    couverture_code = _couverture_tokens(_tokens_significatifs(requete), clause.code_clause)
    couverture_selection = _couverture_tokens(_tokens_significatifs(requete), selected_text)

    return max(
        ratio_titre,
        0.90 * couverture_titre,
        0.60 * couverture_description,
        0.70 * couverture_code,
        0.55 * couverture_selection,
    )


def _candidat(clause: ContractClauseLibrary, score: float, source: str) -> dict[str, Any]:
    return {
        "code_clause": clause.code_clause,
        "titre_clause": clause.titre_clause,
        "document_type": clause.document_type,
        "statut_contenu": clause.statut_contenu,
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


def resolve_clause_reference(
    db: Session,
    *,
    document_type: str,
    query: str | None = None,
    current_clause_code: str | None = None,
    selected_text: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Resout une reference de clause sans halluciner de code.

    Priorites :
    1. code technique ecrit dans la question ;
    2. `current_clause_code` fourni par l'editeur si la question est
       generique (« cette clause », « elle ») ;
    3. titre exact ;
    4. correspondance textuelle explicable.

    Le statut `exact` signifie qu'un seul candidat est suffisamment fort.
    Une correspondance approximative ou multiple renvoie `ambiguous` afin que
    l'agent demande confirmation a l'utilisateur.
    """
    query = (query or "").strip()
    if not query and not current_clause_code:
        return _resultat(
            status="needs_clarification",
            document_type=document_type,
            query=query,
            candidates=[],
            message="Precisez le nom ou le code de la clause a expliquer.",
        )

    if current_clause_code and _reference_is_generic(query):
        clause = get_by_code(db, document_type=document_type, code_clause=current_clause_code)
        if clause is None:
            return _resultat(
                status="not_found",
                document_type=document_type,
                query=query,
                candidates=[],
                message=(
                    f"Le code de clause de contexte '{current_clause_code}' "
                    "est introuvable dans le document selectionne."
                ),
            )
        return _resultat(
            status="exact",
            document_type=document_type,
            query=query,
            candidates=[_candidat(clause, 1.0, "context")],
            message="Clause resolue depuis le contexte de la page.",
        )

    # Un code technique copie dans le message est plus fiable qu'un titre.
    code_direct = get_by_code(db, document_type=document_type, code_clause=query)
    if code_direct is not None:
        return _resultat(
            status="exact",
            document_type=document_type,
            query=query,
            candidates=[_candidat(code_direct, 1.0, "code")],
            message="Clause resolue depuis le code technique.",
        )

    clauses = (
        db.query(ContractClauseLibrary)
        .filter(ContractClauseLibrary.document_type == document_type)
        .all()
    )
    scored = [
        (clause, _score_clause(requete=query, clause=clause, selected_text=selected_text))
        for clause in clauses
    ]
    scored = [(clause, score) for clause, score in scored if score >= _SCORE_MIN_CANDIDAT]
    scored.sort(key=lambda item: item[1], reverse=True)
    candidats = [_candidat(clause, score, "catalogue") for clause, score in scored[: max(1, limit)]]

    if not candidats:
        return _resultat(
            status="not_found",
            document_type=document_type,
            query=query,
            candidates=[],
            message="Aucune clause correspondante n'a ete trouvee dans ce document.",
        )

    if len(candidats) == 1 and candidats[0]["score"] >= _SCORE_EXACT:
        return _resultat(
            status="exact",
            document_type=document_type,
            query=query,
            candidates=candidats,
            message="Clause resolue depuis le catalogue.",
        )

    return _resultat(
        status="ambiguous",
        document_type=document_type,
        query=query,
        candidates=candidats,
        message="Plusieurs clauses correspondent ou la correspondance est approximative : confirmez la clause.",
    )
