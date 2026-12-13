"""Table `obligations_documentaire` — la checklist légale d'un document (C-01).

Trois colonnes utiles, rien de plus (spec, option B) : `document_type`,
`obligation`, `base_legale`. Pas d'ancrage, pas de gravité, pas de source de
vérification : C-01 demande au LLM si l'obligation est traitée *quelque part*
dans le document, et lui fait juger la gravité.

Seuls les `statuts` ont une checklist : un pacte n'a pas d'obligation légale de
contenu (il n'est jamais audité en famille LEG).

Le modèle Bpifrance n'en est PAS la source : Wink génère depuis ce modèle,
l'utiliser comme référentiel serait circulaire. La source est le Code civil et
le Code de commerce, chaque ligne portant sa `base_legale` pour que
l'utilisateur puisse vérifier lui-même — seul contrepoint à l'absence de
juriste pour relire la liste.

La table est alimentée une fois, en amont, par
`scripts/statuts_sas/seed_obligations_documentaire.py`.
"""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base


class ObligationDocumentaire(Base):
    __tablename__ = "obligations_documentaire"
    __table_args__ = (
        UniqueConstraint("document_type", "obligation", name="uq_obligations_documentaire"),
        CheckConstraint("document_type IN ('statuts')", name="ck_obligations_document_type"),
        Index("ix_obligations_documentaire_type", "document_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    obligation: Mapped[str] = mapped_column(Text, nullable=False)
    """Ce que le document doit contenir, en une phrase. C'est ce que
    l'utilisateur lit dans le rapport."""
    base_legale: Mapped[str] = mapped_column(Text, nullable=False)
    """Citation d'article (ex. « C. com. L210-2 »). Obligatoire : une obligation
    sans source ne peut pas être vérifiée par l'utilisateur."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
