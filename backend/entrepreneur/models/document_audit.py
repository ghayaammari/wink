"""Table `document_audits` — un rapport d'analyse par version de document.

Rattachée à `document_versions.id` et non à `documents.id` : une analyse est
un **constat sur une version figée**. Régénérer le document produit une version
2, donc un rapport distinct, et le rapport de la v1 reste consultable et
**diffable** avec celui de la v2 (« 5 anomalies résolues, 2 nouvelles »). Un
rapport attaché au document perdrait cet historique au premier renouvellement.

Aucun verdict n'est stocké : voir `agents/document_audit_agent/rapport.py`. Le
champ `perimetre` tient ce qui a été vérifié, `compteurs` est recalculé à la
lecture depuis les anomalies (jamais écrit à la main : un compteur saisi désa
ynchronisé affiche un total faux, c'est-à-dire exactement le faux silence que
le chantier cherche à éviter).

`statut` permet à un rapport en cours d'être lu (barre de progression côté
frontend) sans être confondu avec un rapport terminé.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base

STATUT_EN_COURS = "en_cours"
STATUT_TERMINE = "termine"
STATUT_PARTIEL = "partiel"
STATUT_ECHEC = "echec"
STATUTS_AUDIT = (STATUT_EN_COURS, STATUT_TERMINE, STATUT_PARTIEL, STATUT_ECHEC)


class DocumentAudit(Base):
    __tablename__ = "document_audits"
    __table_args__ = (
        # Un rapport par version. Un audit est reproductible : meme version,
        # meme resultat. Relancer sur la meme version doit echouer ou
        # regenerer, jamais s'empiler.
        UniqueConstraint("document_version_id", name="uq_document_audits_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    statut: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=STATUT_EN_COURS
    )
    # [{code_controle, libelle, statut, nb_anomalies, duree_ms, detail}] --
    # ce qui a ete verifie, y compris ce qui n'a PAS pu l'etre.
    perimetre: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    # {'bloquant': n, 'important': n, 'mineur': n, 'total': n} -- recalcule a
    # la lecture, jamais lu depuis cette colonne si elle diverge.
    compteurs: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    analyse_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    duree_ms: Mapped[int | None] = mapped_column(nullable=True)
    # Le message quand le rapport est `partiel` ou `echec`, en clair pour
    # l'utilisateur. NULL quand tout a ete effectue.
    message_statut: Mapped[str | None] = mapped_column(Text, nullable=True)
