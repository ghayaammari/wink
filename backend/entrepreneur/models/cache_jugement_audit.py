"""Table `cache_jugements_audit` — le cache des réponses LLM de l'audit documentaire.

Service 1.1.17, contrôles LLM (C-01 aujourd'hui, C-11 demain).

## Un cache, pas un référentiel

Un appel LLM n'est pas parfaitement déterministe, même à température 0. Sans
cache, auditer deux fois la même version donnerait deux listes d'anomalies
différentes, ce qui viole la reproductibilité (spec 1-P.1). Cette table fige la
réponse du modèle : le second audit relit au lieu de rappeler.

La clé est `llm_commun.cle_cache` : `sha256(document_version_id | identifiant |
version_prompt)`. La version du prompt est DANS la clé : modifier un prompt
invalide tout seul les anciennes réponses, il n'y a rien à purger à la main. Pas
de validation humaine non plus : ce n'est pas une donnée de référence.

## Pourquoi pas de clé étrangère vers `document_versions`

La clé est un hash : la version n'en est pas extractible. Une ligne dont la
version a été supprimée reste donc là, inutile mais inoffensive.
**Dette technique assumée** : prévoir une purge par `created_at` si la table
grossit (une ligne ~ quelques centaines d'octets, ~5 lignes par audit de statuts).

## Table générique

Aucune colonne propre à C-01 : C-11 réutilise la même table.
"""
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.shared.database import Base


class CacheJugementAudit(Base):
    __tablename__ = "cache_jugements_audit"

    cle: Mapped[str] = mapped_column(String(64), primary_key=True)
    """Hexadécimal SHA-256 : 64 caractères, toujours."""
    valeur: Mapped[str] = mapped_column(Text, nullable=False)
    """Le JSON décodé avec succès de la réponse du modèle, re-sérialisé. Jamais
    une réponse invalide (voir `llm_commun.appeler_json_cache`)."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
