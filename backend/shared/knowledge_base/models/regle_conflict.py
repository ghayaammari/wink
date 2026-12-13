"""Table `regles_conflict` — règles d'interprétation entre deux clauses (C-11).

Service 1.1.17 — `document_audit_agent`, contrôle C-11 (`contradictions_clauses`).

Une ligne par règle, identifiée par une clé fermée `code_regle`. Le LLM reçoit la
liste (clé, description, exemple) dans son prompt et choisit une clé par
contradiction ; le code va ensuite chercher `description_regle` et `base_legale`
ici — jamais la formulation du LLM (spec, phase 3).

`base_legale` est NULLABLE, volontairement : `specifique` est un principe de
doctrine, sans article précis. Elle est calculée au seed depuis les
sources (`regles_conflict_sources`) ; NULL = « aucun article, principe doctrinal
validé par un humain », pas un oubli de collecte.

Alimentée une fois, en amont, par `scripts/statuts_sas/seed_regles_conflict.py`.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base

# Clés fermées (spec INT-3, révisée le 2026-10-04 : `generalite` fusionnée dans
# `specifique`, `recence` retirée — dans un seul document, l'ordre des articles
# n'est pas une chronologie, et la règle aurait fabriqué des résolutions fausses).
# Source unique : le seed valide le fichier contre cette liste, le
# tool la réutilisera. Ajouter une clé = l'ajouter ici + une ligne au fichier JSON.
CODES_REGLE_CONFLICT = ("specifique", "complementaire", "silence", "redaction_ecrit")


class RegleConflict(Base):
    __tablename__ = "regles_conflict"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    code_regle: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    description_regle: Mapped[str] = mapped_column(Text, nullable=False)
    """Énoncé en langage clair, affiché tel quel à l'utilisateur."""
    exemple: Mapped[str] = mapped_column(Text, nullable=False)
    """Exemple court, envoyé au LLM dans le prompt pour reconnaître le cas."""
    base_legale: Mapped[str | None] = mapped_column(Text, nullable=True)
    """« C. civ. 1189 » ; NULL pour un principe sans article précis."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
