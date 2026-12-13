"""Le cache des jugements LLM de l'audit, branché sur la base (service 1.1.17).

Implémente le protocole `agents.document_audit_agent.llm_commun.CacheJugements`
(`get` / `set`). L'agent ne connaît que ce protocole : il ne sait pas que le
cache est une table, et ne lit jamais la base.

## Pourquoi un `commit` à chaque écriture

Un audit LLM dure plusieurs minutes (jusqu'à plusieurs appels sur limite de débit
429). Si le job est interrompu (redémarrage du serveur, erreur au 4ᵉ lot), les
réponses déjà obtenues sont conservées : le nouvel audit ne repaie pas les lots
déjà jugés. Sans ce commit, tout partirait avec la transaction.

## Pourquoi un upsert

Deux audits de la même version peuvent tourner en même temps (double clic,
spec 1-P.3 : chaque clic crée un rapport). Les deux écrivent la même clé ; sans
`ON CONFLICT`, le second plantait sur la clé primaire.
"""
from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.entrepreneur.models.cache_jugement_audit import CacheJugementAudit


class CacheJugementsDB:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get(self, cle: str) -> str | None:
        ligne = self._db.get(CacheJugementAudit, cle)
        return ligne.valeur if ligne is not None else None

    def set(self, cle: str, valeur: str) -> None:
        requete = insert(CacheJugementAudit).values(cle=cle, valeur=valeur)
        self._db.execute(
            requete.on_conflict_do_update(
                index_elements=["cle"], set_={"valeur": requete.excluded.valeur}
            )
        )
        self._db.commit()
