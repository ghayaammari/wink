"""Table `regles_conflict_sources` — les articles qui fondent une règle (C-11).

Même rôle que `obligations_documentaire_sources` : relation plusieurs-à-plusieurs
entre `regles_conflict` et `legal_texts`, portant la preuve (`extrait_source` =
phrase EXACTE de l'article). Une règle sans article n'a simplement aucune ligne
ici (contrairement aux obligations, qui en exigent au moins une).
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base


class RegleConflictSource(Base):
    __tablename__ = "regles_conflict_sources"
    __table_args__ = (
        UniqueConstraint("regle_id", "legal_text_id", name="uq_regles_conflict_sources_regle_article"),
        Index("ix_regles_conflict_sources_regle_id", "regle_id"),
        Index("ix_regles_conflict_sources_legal_text_id", "legal_text_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    regle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("regles_conflict.id", ondelete="CASCADE", name="fk_regles_conflict_sources_regle"),
        nullable=False,
    )
    legal_text_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("legal_texts.id", ondelete="RESTRICT", name="fk_regles_conflict_sources_legal_text"),
        nullable=False,
    )
    extrait_source: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
