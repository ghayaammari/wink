"""Journal interne de complétude structurelle (spec 1-P.4 / 1-P.6).

*Le document respecte-t-il son propre gabarit : quelles sections `obligatoire`
du modèle ne sont pas dans ce document ?*

**Ce n'est PAS un contrôle d'audit.** Il vit dans `tools/` par rangement
(un fichier = une responsabilité), mais :

- il n'est dans aucune liste `CONTROLES_*` de l'orchestrateur ;
- il n'a ni `CODE_CONTROLE`, ni `LIBELLE`, ni `executer()` ;
- il ne produit aucune `Anomalie` et n'apparaît pas dans le périmètre du rapport.

Il écrit une ligne de log `INFO` pour l'équipe Wink, rien d'autre.

## Pourquoi un simple log, et pourquoi jamais « défaut »

Le gabarit compte 29 ancres de statuts ; un PDF réel n'en imprime que 16. L'entrepreneur
peut décocher des articles : une section obligatoire absente est donc, la plupart du
temps, un **choix**. Le code ne sait pas distinguer « décoché par l'utilisateur » de
« oublié par le générateur » (critère 1-P.6 : pas de verdict que le code ne peut
garantir). On journalise donc un **constat** (attendu / présent / absent), pas un
jugement.

**Dette technique assumée** : pour en faire un vrai signal « bug de Wink », il faudra
connaître les articles décochés. Tant que cette information n'est pas dans
`ContexteAudit`, ce journal reste informatif.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from agents.document_audit_agent.contexte_audit import ContexteAudit

logger = logging.getLogger(__name__)

MAX_CODES_LOGUES = 30
"""Garde le log lisible : le total reste exact, la liste est plafonnée."""


@dataclass
class ConstatStructurel:
    """Le constat, rendu pour les tests ; le log n'est que sa mise en forme."""

    attendues: int = 0
    presentes: int = 0
    absentes: list[str] = field(default_factory=list)


def constater(contexte: ContexteAudit) -> ConstatStructurel:
    """Compare les sections obligatoires du gabarit à celles du document. Pur, sans log."""
    obligatoires = {code for code, s in contexte.gabarit.items() if s.obligatoire}
    presentes = obligatoires & set(contexte.sections_presentes)
    return ConstatStructurel(
        attendues=len(obligatoires),
        presentes=len(presentes),
        absentes=sorted(obligatoires - presentes),
    )


def journaliser(contexte: ContexteAudit) -> ConstatStructurel | None:
    """Écrit le constat en `INFO`. Ne lève jamais, ne retourne rien à afficher.

    `None` si le gabarit est vide (contexte sans modèle) : on ne journalise pas
    « 0 attendue / 0 absente », qui se lirait « tout est complet ».
    """
    try:
        if not contexte.gabarit:
            logger.info(
                "Completude structurelle %s : gabarit indisponible, rien compare",
                contexte.document_version_id,
            )
            return None
        constat = constater(contexte)
        liste = ", ".join(constat.absentes[:MAX_CODES_LOGUES])
        if len(constat.absentes) > MAX_CODES_LOGUES:
            liste += " ..."
        logger.info(
            "Completude structurelle %s (%s) : %d section(s) obligatoire(s) au gabarit, "
            "%d dans le document, %d absente(s) [constat, pas un defaut : article "
            "possiblement decoche]%s",
            contexte.document_version_id,
            contexte.document_type,
            constat.attendues,
            constat.presentes,
            len(constat.absentes),
            f" : {liste}" if liste else "",
        )
        return constat
    except Exception:  # noqa: BLE001 -- un journal ne doit jamais faire tomber un audit
        logger.exception("Journal de completude structurelle en echec")
        return None


__all__ = ["ConstatStructurel", "constater", "journaliser"]
