"""Le vrai modèle de langage des contrôles LLM de l'audit documentaire (service 1.1.17).

L'agent d'audit ne connaît ni Groq ni le réseau : il reçoit `appel_llm(systeme,
utilisateur) -> str` dans son contexte (`ContexteAudit.appel_llm`). Ce module est
l'endroit où cette fonction est fabriquée à partir de la config
(`llm_config.yaml`, section `document_audit_llm`).

Reprise sur limite de débit (429) : les attentes sont plus longues que celles du
pipeline d'ingestion, parce qu'un audit envoie des lots de plusieurs milliers de
jetons et que le compte gratuit plafonne à quelques milliers de jetons par minute.
Toute autre erreur est remontée telle quelle : le contrôle appelant la traite
(il ne devine jamais un résultat).

## Plusieurs clés (`GROQ_API_KEYS_audit_agent`)

Les clés de l'agent d'audit viennent de leur propre variable, pas de `GROQ_API_KEY` :
un audit consomme beaucoup de jetons et ne doit pas vider le quota des autres agents.
Sur un 429, la clé part en pause (la durée annoncée par Groq, ou 10 s à défaut) et
l'appel est refait IMMÉDIATEMENT avec une autre clé, sans dormir. On ne dort que si
toutes les clés sont en pause. Les pauses sont mémorisées pour tout le processus
(`_POOLS`) : une clé dont le quota JOURNALIER est fini n'est pas réessayée par
l'audit suivant. Sans cette variable, on retombe sur `GROQ_API_KEY` (une seule clé).

Le client Groq est créé avec `max_retries=0` : sinon le SDK dort lui-même (38 s vu
dans les logs) avant de laisser remonter le 429, et la bascule n'est plus immédiate.
Les pannes passagères (réseau, 5xx) que le SDK reprenait sont reprises ici.
"""
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable

from groq import Groq

from agents.config.loader import get_llm_config
from agents.shared.groq_runtime.key_pool import GroqKeyPool, get_api_keys_from_variable

logger = logging.getLogger(__name__)

VARIABLE_CLES = "GROQ_API_KEYS_audit_agent"
MAX_TRANSITOIRES = 2
PAUSE_TRANSITOIRE = 2.0

ATTENTES_429 = (10, 20, 30, 45, 60)  # secondes ; au-delà, l'erreur est remontée
PAUSE_PAR_DEFAUT = float(ATTENTES_429[0])
"""Pause d'une clé en 429 quand le fournisseur n'annonce aucune attente."""
ATTENTE_MAX = 90.0
"""Si le fournisseur annonce une attente plus longue (limite JOURNALIÈRE de jetons :
« try again in 5m32s » ou plusieurs heures), dormir ne sert à rien : on échoue
tout de suite, au lieu de perdre ~3 minutes en reprises vouées à l'échec."""

_RE_ATTENTE = re.compile(r"try again in\s+((?:\d+(?:\.\d+)?(?:ms|h|m|s))+)", re.IGNORECASE)
_RE_UNITE = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
_SECONDES = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}


def attente_suggeree(message: str) -> float | None:
    """L'attente (secondes) annoncée par le fournisseur dans un message 429, ou
    `None` si le message n'en dit rien. Ex. « Please try again in 5m32.64s »."""
    trouve = _RE_ATTENTE.search(message or "")
    if not trouve:
        return None
    return sum(float(n) * _SECONDES[u] for n, u in _RE_UNITE.findall(trouve.group(1)))


class AppelLLMError(Exception):
    """Configuration absente ou modèle injoignable."""


@dataclass
class CompteurJetons:
    """Jetons réellement comptés par le fournisseur (champ `usage` de chaque réponse).

    Passé à `fabriquer_appel_llm` : la signature `appel(systeme, utilisateur) -> str`
    ne change pas, donc les contrôles et leurs tests n'ont rien à savoir du comptage.
    Ne compte que les appels AUSSI réussis : une reprise après 429 n'a pas de réponse.
    Les jetons de sortie incluent normalement ceux du raisonnement du modèle."""

    appels: int = 0
    entree: int = 0
    sortie: int = 0
    sans_mesure: int = 0
    """Appels réussis dont la réponse ne portait pas d'`usage` : le total est alors
    un minimum, et le dire vaut mieux que l'afficher comme exact."""

    @property
    def total(self) -> int:
        return self.entree + self.sortie

    def enregistrer(self, usage: object) -> None:
        self.appels += 1
        entree = getattr(usage, "prompt_tokens", None)
        sortie = getattr(usage, "completion_tokens", None)
        if not isinstance(entree, int) or not isinstance(sortie, int):
            self.sans_mesure += 1
            return
        self.entree += entree
        self.sortie += sortie


_POOLS: dict[tuple[str, ...], GroqKeyPool] = {}
_VERROU = threading.Lock()


def _reserve_de_cles() -> tuple[GroqKeyPool, list[str]]:
    """Le pool de clés de l'agent d'audit, PARTAGÉ par tous les audits du processus (c'est ce
    qui fait que les pauses survivent d'un audit à l'autre)."""
    cles = get_api_keys_from_variable(VARIABLE_CLES)
    if not cles:
        seule = os.environ.get("GROQ_API_KEY", "").strip()
        cles = [seule] if seule else []
    if not cles:
        raise AppelLLMError(f"{VARIABLE_CLES} (ou GROQ_API_KEY) manquant dans .env.")
    with _VERROU:
        if tuple(cles) not in _POOLS:
            _POOLS[tuple(cles)] = GroqKeyPool(cles, cooldown_s=PAUSE_PAR_DEFAUT)
        return _POOLS[tuple(cles)], cles


def _est_transitoire(exc: Exception) -> bool:
    """Panne passagère que le SDK reprenait seul avant `max_retries=0`."""
    statut = getattr(exc, "status_code", None)
    if isinstance(statut, int) and (statut in (408, 409) or statut >= 500):
        return True
    return type(exc).__name__ in ("APIConnectionError", "APITimeoutError")


def fabriquer_appel_llm(
    controle: str,
    compteur: CompteurJetons | None = None,
    signaler_attente: Callable[[float], None] | None = None,
) -> Callable[[str, str], str]:
    """`appel(systeme, utilisateur) -> str` pour un contrôle de la section
    `document_audit_llm`. Lève `AppelLLMError` si la clé API ou la config manque.
    `compteur` (facultatif) accumule les jetons consommés par cette fonction.
    `signaler_attente` (facultatif) : appelée avec le nombre de secondes juste avant une
    pause où TOUTES les clés sont en limite, puis avec `0` quand la pause est finie.
    Sert à dire à l'utilisateur « en pause, reprise dans environ 1 minute » ; ce module
    ne sait pas qui écoute, et une erreur du rappel n'interrompt jamais l'appel."""

    def _signaler(secondes: float) -> None:
        if signaler_attente is None:
            return
        try:
            signaler_attente(secondes)
        except Exception:  # noqa: BLE001
            logger.exception("Rappel d'attente LLM en echec (ignore)")
    config = get_llm_config().get("document_audit_llm", {}).get(controle)
    if config is None:
        raise AppelLLMError(f"config absente : document_audit_llm.{controle}")
    pool, cles = _reserve_de_cles()
    clients: dict[str, Groq] = {}

    def client_de(cle: str) -> Groq:
        if cle not in clients:
            clients[cle] = Groq(api_key=cle, max_retries=0)
        return clients[cle]

    def appel(systeme: str, utilisateur: str) -> str:
        limites = 0
        transitoires = 0
        pauses = 0
        budget = pool.size + len(ATTENTES_429)  # nombre de 429 tolérés avant d'abandonner
        while True:
            cle = pool.acquire()
            try:
                reponse = client_de(cle).chat.completions.create(
                    model=config["model"],
                    messages=[
                        {"role": "system", "content": systeme},
                        {"role": "user", "content": utilisateur},
                    ],
                    response_format={"type": "json_object"},
                    temperature=config["temperature"],
                )
                if compteur is not None:
                    compteur.enregistrer(getattr(reponse, "usage", None))
                return reponse.choices[0].message.content or "{}"
            except Exception as exc:  # noqa: BLE001
                if _est_transitoire(exc) and transitoires < MAX_TRANSITOIRES:
                    transitoires += 1
                    time.sleep(PAUSE_TRANSITOIRE)
                    continue
                if getattr(exc, "status_code", None) != 429:
                    raise
                limites += 1
                suggeree = attente_suggeree(str(exc))
                pool.cooldown(cle, suggeree if suggeree is not None else PAUSE_PAR_DEFAUT)
                if limites >= budget:
                    raise
                attente = pool.seconds_until_available()
                if attente == 0:
                    # Une autre clé est libre : on la prend tout de suite, sans dormir.
                    logger.info(
                        "Groq : clé %d/%d en limite de débit, bascule sur une autre clé.",
                        cles.index(cle) + 1, len(cles),
                    )
                    continue
                if attente > ATTENTE_MAX:
                    raise  # toutes les clés sont en limite JOURNALIÈRE : inutile d'attendre
                logger.info("Groq : toutes les clés sont en pause, attente de %.0f s.", attente)
                duree = max(attente, ATTENTES_429[min(pauses, len(ATTENTES_429) - 1)])
                _signaler(duree)
                time.sleep(duree)
                _signaler(0.0)
                pauses += 1

    return appel
