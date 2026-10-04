"""Table `obligations_documentaire` — les checklists de complétude d'un document.

Trois questions distinctes, **une seule table** :

- `inpi_greffe` : « le greffe va-t-il l'accepter ? » — forme, mentions,
  signatures, cohérence, délai de dépôt. Gravité `bloquant` si absente.
- `code_commerce` : « est-ce légal ? » — ce que la loi impose de dire
  (C. com. L227-1 et suivants). Gravité `important`.

Elles ont la **même forme** (obligation, ancrage, base légale) et sont
consommées par le **même contrôle** (C-01). Ce qui les distingue tient dans
deux colonnes, `source_verification` et `gravite_si_manquante` : deux tables
obligeraient à dupliquer à la fois la structure et le contrôle.

## Le modèle Bpifrance n'est pas une checklist

Le modèle n'est **pas** une source de conformité, et c'est une décision
délibérée : Wink génère déjà ses documents depuis ce modèle, donc l'utiliser
comme référentiel de contrôle serait circulaire. Le modèle dit lui-même qu'il
« ne se substitue pas aux conseils des professionnels du droit ».

L'information n'est pas perdue, elle change de côté : l'agent d'explication peut
dire « le modèle prévoit aussi une clause sur la médiation, vous ne l'avez pas
retenue ». L'audit, lui, ne peut pas dire « il vous manque un point de
conformité » — ce serait juger un choix de l'utilisateur.

## `statut_contenu` reste, mais sans gate de relecture

Le chantier n'a pas de juriste pour relire ces checklists. Le champ reste donc
pour tracer la provenance (`extrait_automatique` par défaut), mais il ne
conditionne **rien** : pas de statuts « non validés » exclus, pas d'écran de
validation. Une checklist non relue mais affichée, avec sa base légale, vaut
mieux qu'une checklist exacte mais invisible.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base

SOURCE_INPI_GREFFE = "inpi_greffe"
SOURCE_CODE_COMMERCE = "code_commerce"
SOURCES_VERIFICATION = (SOURCE_INPI_GREFFE, SOURCE_CODE_COMMERCE)

STATUT_EXTRAIT_AUTOMATIQUE = "extrait_automatique"
STATUT_VALIDE_HUMAIN = "valide_humain"
STATUTS_CONTENU = (STATUT_EXTRAIT_AUTOMATIQUE, STATUT_VALIDE_HUMAIN)


class ObligationDocumentaire(Base):
    __tablename__ = "obligations_documentaire"
    __table_args__ = (
        UniqueConstraint(
            "document_type", "source_verification", "ancrage", name="uq_obligations_documentaire"
        ),
        CheckConstraint(
            "document_type IN ('statuts','pacte_fondateurs')", name="ck_obligations_document_type"
        ),
        CheckConstraint(
            "source_verification IN ('inpi_greffe','code_commerce')",
            name="ck_obligations_source_verif",
        ),
        CheckConstraint(
            "gravite_si_manquante IN ('bloquant','important','mineur')",
            name="ck_obligations_gravite",
        ),
        Index("ix_obligations_documentaire_type", "document_type", "source_verification"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    """Un pacte n'a PAS de checklist `inpi_greffe` : il n'est pas depose au
    greffe. Le controle C-01 filtre donc par `source_verification` et un pacte
    ne peut structurellement pas heritage des obligations de depot."""
    obligation: Mapped[str] = mapped_column(Text, nullable=False)
    """Ce que le document doit contenir, en une phrase. C'est ce que
    l'utilisateur lit dans le rapport."""
    ancrage: Mapped[str] = mapped_column(String(255), nullable=False)
    """Ce sur quoi le controle s'appuie : un `code_section` du gabarit quand
    l'obligation porte sur un bloc, un `article_reference`, ou une cle
    fonctionnelle quand elle porte sur l'ensemble du document."""
    base_legale: Mapped[str] = mapped_column(Text, nullable=False)
    source_verification: Mapped[str] = mapped_column(String(30), nullable=False)
    gravite_si_manquante: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'important'")
    )
    reference_externe: Mapped[str | None] = mapped_column(Text, nullable=True)
    """URL INPI / Legifrance. Optionnelle : une base legale interne suffit,
    mais la reference externe permet a l'utilisateur de verifier lui-meme --
    ce qui est le seul contrepoint a l'absence de juriste."""
    statut_contenu: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'extrait_automatique'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
