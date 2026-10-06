"""Le contrat de suivi d'un audit : ce que l'agent *signale*, sans savoir qui l'écoute.

## Pourquoi un contrat ici

L'agent ne lit pas la base et ne décide pas de la persistance (voir
`document_audit_agent.py`). Mais l'écran doit montrer l'avancement pendant que les
contrôles LLM tournent, ce qui demande d'écrire en base **entre** deux contrôles.
L'agent signale donc ses étapes à un `SuiviAudit` injecté ; le backend l'implémente
(`document_audit_progression_service.py`). Sans suivi (tests, usage hors backend),
rien ne change.

## Ce que le suivi ne doit jamais faire

Casser l'audit. Chaque appel est enveloppé par `signaler` : une erreur de suivi est
journalisée, l'audit continue. La progression est un confort d'affichage ; les
anomalies, elles, sont le résultat.
"""
from __future__ import annotations

import logging
from typing import Protocol

from agents.document_audit_agent.anomalie import Anomalie
from agents.document_audit_agent.rapport import RapportAudit

logger = logging.getLogger(__name__)


class SuiviAudit(Protocol):
    def controle_demarre(self, code_controle: str) -> None: ...

    def avancement(self, code_controle: str, fait: int, total: int) -> None:
        """Un lot (ou un appel) du contrôle vient de se terminer : `fait` sur `total`."""

    def controle_termine(
        self, code_controle: str, rapport: RapportAudit, trouves: list[Anomalie]
    ) -> None:
        """Le contrôle a fini (avec ou sans anomalie, ou non effectué). Son entrée de
        périmètre est la dernière de `rapport.perimetre`."""

    def explications_demarrees(self) -> None: ...

    def explications_terminees(self) -> None: ...


def signaler(suivi: SuiviAudit | None, evenement: str, *args) -> None:
    """Appelle `suivi.<evenement>(*args)` ; sans suivi, ne fait rien ; ne lève jamais."""
    if suivi is None:
        return
    try:
        getattr(suivi, evenement)(*args)
    except Exception:  # noqa: BLE001
        logger.exception("Suivi d'audit : l'evenement %s a echoue (l'audit continue)", evenement)
