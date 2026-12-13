"""Table `obligations_documentaire_sources` — les articles qui fondent une obligation.

Relation plusieurs-à-plusieurs entre `obligations_documentaire` et
`legal_texts`, portant la preuve : `extrait_source` est la phrase EXACTE de
l'article (`legal_texts.texte_brut`) dont l'obligation est tirée. Le script
d'extraction vérifie par code que cet extrait figure bien dans le texte de
l'article avant d'écrire la ligne.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base


class ObligationDocumentaireSource(Base):
    __tablename__ = "obligations_documentaire_sources"
    __table_args__ = (
        UniqueConstraint("obligation_id", "legal_text_id", name="uq_oblig_sources_obligation_article"),
        Index("ix_oblig_sources_obligation_id", "obligation_id"),
        Index("ix_oblig_sources_legal_text_id", "legal_text_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    obligation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("obligations_documentaire.id", ondelete="CASCADE", name="fk_oblig_sources_obligation"),
        nullable=False,
    )
    legal_text_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("legal_texts.id", ondelete="RESTRICT", name="fk_oblig_sources_legal_text"),
        nullable=False,
    )
    extrait_source: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
