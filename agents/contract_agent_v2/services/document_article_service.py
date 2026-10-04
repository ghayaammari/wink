"""Service commun de lecture des articles du document.

Un « article » ici est une famille de `document_templates` partageant le même
`article_reference`. Ce service ne lit jamais une session de génération et ne
cherche jamais un article dans `legal_texts`.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from sqlalchemy.orm import Session

from backend.shared.knowledge_base.models.document_template import DocumentTemplate

_PREFIXE_ENTETE_ARTICLE = "titre_article_"


def normaliser_texte(valeur: str | None) -> str:
    if not valeur:
        return ""
    decompose = unicodedata.normalize("NFKD", valeur)
    sans_accents = "".join(c for c in decompose if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", sans_accents.casefold()).strip()


def normaliser_article_reference(valeur: str | None) -> str:
    """Accepte `2`, `Article 2`, `article_2` et `preambule`."""
    normalise = normaliser_texte(valeur)
    normalise = re.sub(r"^article\s+", "", normalise)
    return normalise.replace(" ", "")


def est_entete_article(section: DocumentTemplate) -> bool:
    return section.code_section.startswith(_PREFIXE_ENTETE_ARTICLE)


def lister_templates_document(db: Session, *, document_type: str) -> list[DocumentTemplate]:
    return (
        db.query(DocumentTemplate)
        .filter(DocumentTemplate.document_type == document_type)
        .order_by(DocumentTemplate.ordre)
        .all()
    )


def _groupe_article(section: DocumentTemplate) -> dict[str, Any] | None:
    reference = normaliser_article_reference(section.article_reference)
    if not reference:
        return None
    return {
        "article_reference": section.article_reference,
        "article_reference_normalisee": reference,
        "article_title": None,
        "header_code_section": None,
        "sections": [],
    }


def grouper_articles(
    db: Session,
    *,
    document_type: str,
) -> list[dict[str, Any]]:
    """Retourne les groupes d'articles réellement renseignés dans la DB.

    Le groupe est considéré comme « nourri » uniquement si au moins une ligne
    possède `article_reference`. Les titres sont lus sur les lignes
    `titre_article_*`; aucune Similarité ni session n'est utilisée.
    """
    groups: dict[str, dict[str, Any]] = {}
    for section in lister_templates_document(db, document_type=document_type):
        group = groups.get(normaliser_article_reference(section.article_reference))
        if group is None:
            group = _groupe_article(section)
            if group is None:
                continue
            groups[group["article_reference_normalisee"]] = group
        group["sections"].append(section)
        if est_entete_article(section):
            group["article_title"] = section.titre_affiche
            group["header_code_section"] = section.code_section

    result = list(groups.values())
    for group in result:
        group["sections"].sort(key=lambda section: section.ordre)
    result.sort(key=lambda group: group["sections"][0].ordre)
    return result


def trouver_article(
    db: Session,
    *,
    document_type: str,
    article_reference: str,
) -> dict[str, Any] | None:
    reference_normalisee = normaliser_article_reference(article_reference)
    if not reference_normalisee:
        return None
    return next(
        (
            group
            for group in grouper_articles(db, document_type=document_type)
            if group["article_reference_normalisee"] == reference_normalisee
        ),
        None,
    )
