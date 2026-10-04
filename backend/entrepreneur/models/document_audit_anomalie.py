"""Table `document_audit_anomalies` — une ligne par anomalie detectee.

Le grain est l'anomalie, pas le document : c'est ce qui permet a l'utilisateur de
**signaler une anomalie comme fausse** et a l'editeur de mesurer la derive d'un
controle. Le champ `signalee_fausse_motif` transforme la contrainte « pas de
juriste » en corpus de correction — personne ne valide mieux que les
utilisateurs sur leurs propres documents.

`source` et `confiance` sont stockees, pas recalculees : elles decrivent le
controle qui a produit l'anomalie, pas l'anomalie elle-meme. L'historique de ce
que l'automatique a produit vaut meme quand le prompt a change depuis.

La contrainte d'unicite `(audit_id, code, cible, champ)` empeche deux fois la
meme constatation sur le meme champ du meme bloc. Un controle qui tourne deux
fois sur le meme bloc (LLM non deterministe, controle appele en double) echoue
alors bruyamment plutot que d'inflater les compteurs.

`champ` est dans la cle, et c'est corrige. La contrainte etait d'abord
`(audit_id, code, cible)`, ce qui suffisait pour un constat ancre sur une
section — mais pas pour un constat ancre sur une PAGE : le PDF d'un statuts
imprime 14 placeholders differents, tous signales avec la meme `cible`
(`equipe_capital`), et la base n'en acceptait qu'un. Le rapport entier mourait
sur une `UniqueViolation`. Voir la migration `c3e7a91b4d25`.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base


class DocumentAuditAnomalie(Base):
    __tablename__ = "document_audit_anomalies"
    __table_args__ = (
        UniqueConstraint("audit_id", "code", "cible", "champ", name="uq_doc_audit_anon"),
        CheckConstraint(
            "gravite IN ('bloquant','important','mineur')", name="ck_doc_audit_anon_gravite"
        ),
        CheckConstraint(
            "source IN ('code','llm','les_deux')", name="ck_doc_audit_anon_source"
        ),
        CheckConstraint(
            "confiance IN ('haute','moyenne','faible')", name="ck_doc_audit_anon_confiance"
        ),
        CheckConstraint(
            "statut IN ('ouvert','corrigee','signalee_fausse','ignoree')",
            name="ck_doc_audit_anon_statut",
        ),
        Index("ix_doc_audit_anon_audit", "audit_id", "gravite"),
        Index("ix_doc_audit_anon_cible", "audit_id", "cible"),
        Index("ix_doc_audit_anon_controle", "audit_id", "code_controle"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    audit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_audits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # -- identite ---------------------------------------------------------
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    """Identifiant stable et lisible, ex. `capital_divergent`. Sert de cle de
    comptage pour la derive des controles."""
    code_controle: Mapped[str] = mapped_column(String(10), nullable=False)
    """`C-01`..`C-12`. Tracabilite : permet de rejouer un rapport contre une
    autre version de prompt et de mesurer la difference."""
    # -- ou cliquer -------------------------------------------------------
    cible_type: Mapped[str] = mapped_column(String(20), nullable=False)
    """`article` | `clause` | `valeur` | `document` | `page`."""
    cible: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """`code_section` du gabarit. Renseigne par le rattachement de la phase 1 ;
    c'est ce qui permet au frontend d'ouvrir le bon ecran de redaction."""
    cible_libelle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # -- quoi, et pourquoi -------------------------------------------------
    gravite: Mapped[str] = mapped_column(String(20), nullable=False)
    message_court: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    base_legale: Mapped[str | None] = mapped_column(Text, nullable=True)
    """Seulement si la reference a ete retrouvee dans `clause_validity_criteria`
    ou `legal_texts`. Une base legale inventee engage l'editeur : si elle n'est
    pas verifiable, elle est supprimee et l'incertitude renseigne le vide."""
    champ: Mapped[str | None] = mapped_column(String(255), nullable=True)
    valeur_actuelle: Mapped[str | None] = mapped_column(Text, nullable=True)
    correction_proposee: Mapped[str | None] = mapped_column(Text, nullable=True)
    reformulation_proposee: Mapped[str | None] = mapped_column(Text, nullable=True)
    qui_intervient: Mapped[str | None] = mapped_column(String(20), nullable=True)
    regle_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    # -- fiabilite, visible par defaut -------------------------------------
    source: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'code'"))
    confiance: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'moyenne'")
    )
    incertitude: Mapped[str | None] = mapped_column(Text, nullable=True)
    # -- cycle de vie ------------------------------------------------------
    statut: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'ouvert'")
    )
    signalee_fausse_le: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    signalee_fausse_motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    decidee_le: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # -- application en un clic ---------------------------------------------
    valeur_a_appliquer: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    """`{code_section, variable, valeur}` -- uniquement si la valeur est
    CERTAINE (calculee par le code, jamais jugee par un LLM). L'audit ne
    modifie jamais un document genere : il prepare, l'humain applique, et un
    NOUVEAU document est genere."""
    notes: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    @property
    def est_ouvrable(self) -> bool:
        return bool(self.cible) and self.cible_type in ("article", "clause", "valeur")
