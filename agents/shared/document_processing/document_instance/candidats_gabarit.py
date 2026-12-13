"""Candidats de rattachement : les titres que le gabarit sait produire.

Seule partie du rapprochement qui lit la base, et elle ne lit que du **contenu
de reference** : `document_templates` (le squelette) et
`contract_clauses_library` (le clausier). Aucune session, aucun rendu, aucun
tableau d'etat du projet.

C'est volontaire : voir `hierarchie_builder` -- l'identite d'un document derive
de trois etats qui divergent (PDF, session, gabarit), et le seul qui survive
apres la generation est le gabarit. Cette approche marche donc aussi pour un
document uploade par l'utilisateur, pour lequel il n'existe aucune session.

Deux familles de candidats :

- **les ancres** (`titre_article_*`) et les sections a titre propre : le titre
  imprime vient de `document_templates.titre_affiche` ;
- **les clauses** : pour une `variante_obligatoire`, le titre imprime est celui
  de la variante *retenue*, pas celui de la section. Faute de reponses, on
  propose donc toutes les clauses du clausier comme candidats. Elles sont
  uniques par `titre_clause` (verifie sur les deux documents), donc le
  rapprochement reste non ambigu -- et designe un `code_clause`, ce que
  l'agent d'explication consume.

Ce qui n'est volontairement PAS fait : deduire la section proprietaire d'une
clause. Elle passe par `variantes_candidates` ou `reference_id` selon le
comportement de la section, et l'information depend des choix de redaction.
"""
from __future__ import annotations

from agents.shared.document_processing.document_instance.hierarchie_builder import Candidat
from backend.shared.knowledge_base.models.contract_clause_library import ContractClauseLibrary
from backend.shared.knowledge_base.models.document_template import DocumentTemplate


def candidats_gabarit(db, document_type: str) -> list[Candidat]:
    """Tous les titres que le gabarit de ce type de document sait imprimer."""
    candidats: list[Candidat] = []
    sections = (
        db.query(DocumentTemplate)
        .filter(DocumentTemplate.document_type == document_type)
        .order_by(DocumentTemplate.ordre)
        .all()
    )
    for section in sections:
        if not section.titre_affiche:
            continue
        candidats.append(
            Candidat(
                titre=section.titre_affiche,
                code_section=section.code_section,
                article_reference=section.article_reference,
                ordre_gabarit=section.ordre,
            )
        )
    for clause in (
        db.query(ContractClauseLibrary)
        .filter(ContractClauseLibrary.document_type == document_type)
        .order_by(ContractClauseLibrary.code_clause)
        .all()
    ):
        if not clause.titre_clause:
            continue
        candidats.append(
            Candidat(titre=clause.titre_clause, code_clause=clause.code_clause)
        )
    return candidats
