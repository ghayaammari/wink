"""4.B — Tool d'explication : « pourquoi c'est un problème ».

Ce n'est PAS un contrôle d'audit (comme `journal_completude_structurelle`) : il vit dans
`tools/` par rangement, mais il n'est dans aucune liste `CONTROLES_*`, n'a ni
`CODE_CONTROLE` ni `executer()`, et n'ajoute aucune anomalie. Il **complète** des
anomalies déjà détectées par le code, en 2ᵉ temps (`auditer_llm`), dans `Anomalie.explication`.

## Ce qu'il fait, et ce qu'il ne fait jamais

- Il n'écrit JAMAIS dans `message` : les faits (valeurs, articles) restent ceux du code.
  `source` reste `code` (la détection est déterministe ; l'explication est un complément).
- Il ne reçoit JAMAIS le texte du document.
- Si le modèle échoue, le message d'origine reste affiché et `explication` reste `None`.
  L'audit n'est jamais bloqué.

## Deux niveaux, pour économiser le quota (spec 4.B, points 1, 2, 5, 6)

| | `important` | `bloquant` |
|---|---|---|
| Explication | **générique par `code`** | **adaptée au cas** |
| Entrée du modèle | `code` + `message_court` | `code` + `message` + `champ` + valeurs |
| Appels | 1 appel groupé, seulement pour les codes jamais vus | 1 appel groupé par audit |
| Clé de cache | `code` + `version_prompt`, **sans document** | version du document + empreinte des items |

Repli : un bloquant sans valeur exploitable, ou dont l'explication adaptée est absente
ou inexploitable, reçoit l'explication générique de son code.

## Alerter, pas supprimer (décision de l'utilisateur, 2026-10-05)

`_alertes` repère ce qui mériterait un œil humain : un chiffre qui ne vient pas de
l'entrée (générique : un chiffre quelconque), une référence d'article de loi, une
conséquence administrative affirmée (« le greffe refusera… »), un verdict global, un texte
trop long. **Chaque alerte est écrite dans le log (`WARNING`) ; l'explication est
conservée et affichée.** Seule une réponse inexploitable (vide, pas une chaîne) est
écartée : il n'y a alors rien à garder.

## Dette technique assumée

- **Plus aucun garde-fou ne bloque un énoncé juridique inventé** : le prompt l'interdit et
  le log l'alerte, mais l'explication part quand même à l'utilisateur. À relire dans les
  logs sur de vrais documents ; si des alertes se confirment, rétablir un refus.
- Les détections de `_alertes` sont rudimentaires (expressions régulières) : elles
  peuvent alerter à tort ou manquer un cas.
- Aucune relecture humaine des explications génériques (choix de l'utilisateur, 2026-10-05).
  Elles sont stables par `code` (cache) : à relire si le ton pose problème.
- Le résultat d'un échec n'est que journalisé : il n'a pas de place dans le périmètre
  sans faire passer le rapport en `partiel`, ce qui serait faux (le constat est complet).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass

from agents.document_audit_agent.anomalie import (
    FAMILLE_INT,
    FAMILLE_OBS,
    GRAVITE_BLOQUANT,
    GRAVITE_IMPORTANT,
    SOURCE_CODE,
    Anomalie,
    _VERDITS_GLOBAUX,
)
from agents.document_audit_agent.contexte_audit import ContexteAudit
from agents.document_audit_agent.llm_commun import (
    ReponseLLMInvalide,
    VERSION_PROMPT_COMMUN,
    appeler_json,
    appeler_json_cache,
    cle_cache,
    cle_cache_globale,
    construire_prompt_systeme,
)

logger = logging.getLogger(__name__)

NOM = "explication_anomalies"
VERSION_PROMPT = f"expl-{VERSION_PROMPT_COMMUN}.1"
"""Monte quand un prompt ou `_refus` change : les explications en cache sont alors
recalculées d'elles-mêmes (la version est dans la clé)."""

FAMILLES_EXPLIQUEES = frozenset({FAMILLE_INT, FAMILLE_OBS})
GRAVITES_EXPLIQUEES = frozenset({GRAVITE_BLOQUANT, GRAVITE_IMPORTANT})
MAX_CARACTERES = 600

ROLE_GENERIQUE = """\
Tu aides un entrepreneur non juriste à comprendre pourquoi un type de problème, repéré \
automatiquement dans ses statuts, mérite son attention.
Tu reçois une liste de problèmes, chacun avec un `code` et un `titre`. Pour chacun, écris \
2 à 3 phrases simples qui expliquent le PRINCIPE : pourquoi ce genre de problème gêne, en \
termes généraux.
Interdits : tout chiffre, tout nom propre, toute référence à un article de loi, toute \
affirmation sur ce que fera un greffe, un tribunal ou une administration, tout jugement \
sur la validité du document.
Format : {"explications": [{"code": "...", "explication": "..."}]}, un élément par code reçu."""

ROLE_CAS = """\
Tu aides un entrepreneur non juriste à comprendre pourquoi un problème précis, repéré \
automatiquement dans ses statuts, mérite son attention.
Tu reçois une liste de problèmes (`id`, `code`, `titre`, `constat`, `champ`, et les \
valeurs `valeur_document` / `valeur_projet`). Pour chacun, écris 2 à 3 phrases simples qui \
expliquent pourquoi, DANS CE CAS, c'est un problème, en t'appuyant uniquement sur les \
valeurs fournies. Ne reformule pas le constat : complète-le.
Interdits : tout chiffre ou nom qui ne figure pas dans l'entrée, toute référence à un \
article de loi, toute affirmation sur ce que fera un greffe, un tribunal ou une \
administration, tout jugement sur la validité du document.
Format : {"explications": [{"id": 0, "explication": "..."}]}, un élément par id reçu."""

_RE_ENTIERS = re.compile(r"\d+")
_RE_REFERENCE_LEGALE = re.compile(
    r"\b(?:art(?:icle)?s?\.?\s*[LRD]?[\s.\-]*\d+|[LRD][\s.\-]?\d{2,}[\-\d]*|c\.\s*com|code\s+de\s+commerce|code\s+civil)",
    re.IGNORECASE,
)
_RE_CONSEQUENCE_ADMIN = re.compile(
    r"\b(greffe|tribunal|rejet|refus(?:e|er|era|eront|é|ée)?|nullit\w*|sanction\w*|amende\w*|poursuite\w*|illégal\w*|illicite\w*)",
    re.IGNORECASE,
)


@dataclass
class ResultatExplication:
    """Ce qui s'est passé, pour les tests et le journal. Rien de ceci n'est affiché."""

    eligibles: int = 0
    expliquees: int = 0
    appels_ou_cache: int = 0
    indisponible: bool = False

    @property
    def sans_explication(self) -> int:
        return self.eligibles - self.expliquees


# ----------------------------------------------------------------- éligibilité


def eligible(anomalie: Anomalie) -> bool:
    """Spec 4.B point 1 : détectée par le code, INT/OBS, bloquant ou important."""
    return (
        anomalie.source == SOURCE_CODE
        and anomalie.famille in FAMILLES_EXPLIQUEES
        and anomalie.gravite in GRAVITES_EXPLIQUEES
    )


def _valeurs_exploitables(anomalie: Anomalie) -> bool:
    return bool((anomalie.valeur_actuelle or "").strip() or (anomalie.valeur_vivante or "").strip())


# ------------------------------------------------------------------ validation


def _exploitable(texte: object) -> bool:
    """Seule condition pour garder une explication : une chaîne non vide."""
    return isinstance(texte, str) and bool(texte.strip())


def _alertes(texte: str, entree: str | None) -> list[str]:
    """Ce qui, dans cette explication, mérite un œil humain. **N'écarte rien** : la liste
    sert au log (`_journaliser_alertes`).

    `entree` : le texte exact envoyé au modèle pour cet élément ; les chiffres de
    l'explication doivent y figurer. `None` (niveau générique) : aucun chiffre attendu."""
    alertes: list[str] = []
    if len(texte) > MAX_CARACTERES:
        alertes.append("trop longue")
    chiffres = _RE_ENTIERS.findall(texte)
    if entree is None:
        if chiffres:
            alertes.append("chiffre dans une explication générique")
    else:
        connus = set(_RE_ENTIERS.findall(entree))
        inconnus = [c for c in chiffres if c not in connus]
        if inconnus:
            alertes.append(f"chiffre absent de l'entrée : {inconnus[0]}")
    if _RE_REFERENCE_LEGALE.search(texte):
        alertes.append("référence légale")
    if _RE_CONSEQUENCE_ADMIN.search(texte):
        alertes.append("conséquence administrative ou juridique affirmée")
    for motif in _VERDITS_GLOBAUX:
        if motif.search(texte):
            alertes.append("verdict global sur le document")
            break
    return alertes


def _journaliser_alertes(code: object, texte: str, entree: str | None) -> None:
    alertes = _alertes(texte, entree)
    if alertes:
        logger.warning(
            "Explication conservée MAIS à relire (%s) : %s — %r",
            code, " ; ".join(alertes), texte[:200],
        )


def _nettoyer(texte: str) -> str:
    return " ".join(texte.split())


# --------------------------------------------------------------------- cache


def _lire_cache(contexte: ContexteAudit, cle: str) -> str | None:
    cache = contexte.cache_llm
    if cache is None:
        return None
    brut = cache.get(cle)
    if brut is None:
        return None
    try:
        valeur = json.loads(brut)
    except json.JSONDecodeError:
        return None  # entrée corrompue : on recalcule
    texte = valeur.get("explication") if isinstance(valeur, dict) else None
    return texte if isinstance(texte, str) and texte.strip() else None


def _ecrire_cache(contexte: ContexteAudit, cle: str, texte: str) -> None:
    if contexte.cache_llm is not None:
        contexte.cache_llm.set(cle, json.dumps({"explication": texte}, ensure_ascii=False))


# ------------------------------------------------------------------ générique


def _expliquer_generique(
    contexte: ContexteAudit, titres: dict[str, str], resultat: ResultatExplication
) -> dict[str, str]:
    """`{code: explication}`. Les codes déjà en cache ne coûtent rien ; les autres
    partent dans UN seul appel. Lève si l'appel échoue (l'appelant décide)."""
    trouvees: dict[str, str] = {}
    manquants: dict[str, str] = {}
    for code, titre in titres.items():
        en_cache = _lire_cache(contexte, cle_cache_globale(f"explication:{code}", VERSION_PROMPT))
        if en_cache is not None:
            trouvees[code] = en_cache
        else:
            manquants[code] = titre
    if not manquants:
        return trouvees

    utilisateur = json.dumps(
        {"problemes": [{"code": c, "titre": t} for c, t in sorted(manquants.items())]},
        ensure_ascii=False,
    )
    brut = appeler_json(contexte.appel_llm, construire_prompt_systeme(ROLE_GENERIQUE), utilisateur)
    resultat.appels_ou_cache += 1
    for element in _elements(brut):
        code = element.get("code")
        texte = element.get("explication")
        if code not in manquants:
            continue
        if not _exploitable(texte):
            logger.warning("Explication générique inexploitable (%s)", code)
            continue
        propre = _nettoyer(texte)
        _journaliser_alertes(code, propre, None)
        trouvees[code] = propre
        _ecrire_cache(contexte, cle_cache_globale(f"explication:{code}", VERSION_PROMPT), propre)
    return trouvees


# ---------------------------------------------------------------------- au cas


def _item(anomalie: Anomalie) -> dict:
    return {
        "code": anomalie.code,
        "titre": anomalie.message_court,
        "constat": anomalie.message,
        "champ": anomalie.champ,
        "valeur_document": anomalie.valeur_actuelle,
        "valeur_projet": anomalie.valeur_vivante,
    }


def _cle_item(item: dict) -> str:
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def _expliquer_au_cas(
    contexte: ContexteAudit, anomalies: list[Anomalie], resultat: ResultatExplication
) -> dict[str, str]:
    """`{clé de l'item: explication}` pour les bloquants. UN seul appel pour le lot,
    mis en cache avec l'empreinte du lot (donc recalculé si une valeur change)."""
    items = {_cle_item(i): i for i in (_item(a) for a in anomalies)}
    ordre = sorted(items)
    numerotes = [{"id": n, **items[cle]} for n, cle in enumerate(ordre)]
    empreinte = hashlib.sha256("\n".join(ordre).encode("utf-8")).hexdigest()
    cle = cle_cache(contexte.document_version_id, f"explication-cas:{empreinte}", VERSION_PROMPT)
    brut = appeler_json_cache(
        contexte.appel_llm,
        contexte.cache_llm,
        cle,
        construire_prompt_systeme(ROLE_CAS),
        json.dumps({"problemes": numerotes}, ensure_ascii=False),
    )
    resultat.appels_ou_cache += 1
    acceptees: dict[str, str] = {}
    for element in _elements(brut):
        identifiant = element.get("id")
        if not isinstance(identifiant, int) or not 0 <= identifiant < len(ordre):
            continue
        entree = json.dumps(numerotes[identifiant], ensure_ascii=False)
        texte = element.get("explication")
        if not _exploitable(texte):
            logger.warning("Explication au cas inexploitable (%s)", numerotes[identifiant]["code"])
            continue
        propre = _nettoyer(texte)
        _journaliser_alertes(numerotes[identifiant]["code"], propre, entree)
        acceptees[ordre[identifiant]] = propre
    return acceptees


def _elements(brut: object) -> list[dict]:
    if not isinstance(brut, dict) or not isinstance(brut.get("explications"), list):
        raise ReponseLLMInvalide("clé `explications` (liste) attendue")
    return [e for e in brut["explications"] if isinstance(e, dict)]


# ---------------------------------------------------------------------- entrée


def expliquer(contexte: ContexteAudit, anomalies: list[Anomalie]) -> ResultatExplication:
    """Renseigne `explication` sur les anomalies éligibles. Ne lève jamais.

    Appelé UNE fois par audit, en 2ᵉ temps. Une anomalie qui a déjà une explication
    n'est pas retraitée (rejeu d'un 2ᵉ temps)."""
    resultat = ResultatExplication()
    try:
        cibles = [a for a in anomalies if eligible(a)]
        resultat.eligibles = len(cibles)
        a_faire = [a for a in cibles if not a.explication]
        resultat.expliquees = len(cibles) - len(a_faire)
        if not a_faire:
            return resultat
        if contexte.appel_llm is None:
            resultat.indisponible = True
            logger.info("Explication des anomalies : aucun client LLM, rien généré")
            return resultat

        limite = False

        def appeler(fonction, *args):
            """Une panne de quota arrête les appels suivants ; toute autre erreur est
            isolée à son lot."""
            nonlocal limite
            if limite:
                return None
            try:
                return fonction(*args)
            except Exception as exc:  # noqa: BLE001
                resultat.indisponible = True
                limite = getattr(exc, "status_code", None) == 429
                logger.exception("Explication des anomalies en échec (%s)", fonction.__name__)
                return None

        # 1. bloquants avec valeurs : explication adaptée au cas.
        bloquants = [a for a in a_faire if a.gravite == GRAVITE_BLOQUANT and _valeurs_exploitables(a)]
        if bloquants:
            au_cas = appeler(_expliquer_au_cas, contexte, bloquants, resultat) or {}
            for a in bloquants:
                texte = au_cas.get(_cle_item(_item(a)))
                if texte:
                    a.explication = texte

        # 2. tout le reste : explication générique par code (cache partagé).
        restantes = [a for a in a_faire if not a.explication]
        if restantes:
            titres = {a.code: a.message_court for a in restantes}
            generiques = appeler(_expliquer_generique, contexte, titres, resultat) or {}
            for a in restantes:
                if a.code in generiques:
                    a.explication = generiques[a.code]

        resultat.expliquees = sum(1 for a in cibles if a.explication)
        if resultat.sans_explication:
            resultat.indisponible = True
            logger.warning(
                "Explication des anomalies : %d sur %d sans explication (le message d'origine reste)",
                resultat.sans_explication, resultat.eligibles,
            )
        return resultat
    except Exception:  # noqa: BLE001 -- un complément ne doit jamais faire tomber un audit
        logger.exception("Tool d'explication en échec")
        resultat.indisponible = True
        return resultat


__all__ = ["NOM", "VERSION_PROMPT", "ResultatExplication", "eligible", "expliquer"]
