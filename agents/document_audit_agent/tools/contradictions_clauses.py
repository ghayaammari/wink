"""C-11 — Deux clauses des statuts se contredisent-elles ?

Famille **INT** (sous-catégorie INT-3), statuts uniquement (jamais le pacte),
exécution LLM. Les 7 contrôles INT-1/INT-2 comparent des valeurs figées ou des
défauts de rendu ; aucun ne lit le *sens* de deux clauses. C'est ce que fait ici
le modèle — et seulement cela : le code vérifie, localise et choisit la règle.

## Trois phases, un fichier

1. **Détection + justification (LLM)** : UN seul appel sur le document entier
   (tous les blocs ayant du texte — une contradiction se trouve entre deux articles
   éloignés, des lots indépendants la rateraient). C'est le chemin normal, tant que
   la requête tient dans `MAX_CARACTERES_REQUETE`. Au-delà, repli : le document est
   coupé en lots contigus et chaque COUPLE de lots part dans un appel (voir
   « Document trop long »). Le prompt contient aussi la
   liste des règles de `contexte.regles_conflict`. Pour chaque contradiction, le
   modèle rend : les passages en conflit (identifiant de bloc + citation mot pour
   mot, au moins deux blocs différents), un constat (`message`, qui tient lieu de
   justification), une gravité, et un `code_regle` — une clé de la liste, ou `null`.
2. **Localisation (le code, jamais le modèle)** : l'identifiant de bloc rendu est
   résolu vers le bloc extrait, puis `localisation.localiser` donne pour chaque passage
   la phrase COMPLÈTE (la citation du modèle est élargie jusqu'aux bornes de la phrase),
   le titre imprimé précédé de celui de son article, et la page où la phrase commence.
   `cible` est le premier passage dans l'ordre du document, `cibles_additionnelles` les
   autres, `notes` porte la phrase complète et son endroit.
   **Marqueurs** : dans `message_court`, `message` et `incertitude`, le modèle désigne les
   passages par `[1]`, `[2]` (rang dans SA liste `passages`, conservé dans
   `Candidat.ordres_modele` car `passages` est trié dans l'ordre du document). Le code
   remplace chaque marqueur par le titre imprimé (court) ou « article › clause (page N) »
   (long) ; un marqueur inconnu fait mettre le texte neutre. Le modèle n'écrit jamais un
   titre lui-même : il pourrait se tromper, le code ne se trompe pas de passage.
3. **Proposition de résolution** :
   - clé connue qui *tranche* (`specifique`, `redaction_ecrit`) : le code colle
     `description_regle` + `base_legale` lus en base dans `regle_resolution`. Jamais
     la formulation du modèle pour le texte de la règle, seulement sa clé ;
   - clé connue qui *écarte* (`complementaire`, `silence`) : le modèle dit lui-même
     « ce n'est pas une vraie contradiction ». Le constat est **supprimé** du
     rapport (option A) et compté dans le détail du périmètre ;
   - `null` ou clé inconnue : un second appel, restreint à cette contradiction,
     demande une proposition en texte libre. Confiance « faible ».

## Ce que le code garantit

- **Citation vérifiée** pour CHAQUE passage (`llm_commun.citation_retrouvee`) dans
  le bloc cité. Un passage inventé, trop court ou pris dans un autre bloc fait
  tomber toute la contradiction : on ne montre pas à l'utilisateur deux « preuves »
  dont l'une est fausse. Le nombre de signalements écartés ainsi est dit.
- **Confiance plafonnée à « moyenne »** (jamais « haute » : source LLM, règle
  `Anomalie.incoherences`), « faible » pour la proposition libre.
- **Jamais de verdict ni de correction appliquée** : `regle_resolution` est un
  texte explicatif. Un constat du modèle qui contient un verdict global ou dépasse
  8 mots est remplacé par un texte neutre construit par le code.
- **Anomalies distinguables en base** : `champ` = « En conflit avec : <autre passage> »
  (`_champ_distinctif`). Sans lui, deux contradictions qui partent du même article
  violent la contrainte d'unicité de la base et font échouer tout l'audit.
- **Reproductibilité (1-P.1)** : réponses mises en cache. La clé inclut une
  empreinte du texte des règles : modifier une règle en base invalide le cache, sans
  qu'on doive penser à monter `VERSION_PROMPT`.

## Document trop long pour un seul appel

Le fournisseur plafonne la taille d'une requête (jetons par minute : 8 000 pour
`gpt-oss-120b` en offre gratuite). Mesuré sur un vrai statuts de 51 blocs : la requête
dépassait la limite (erreur 413, que reprendre n'arrange pas). `planifier` calcule donc
le plus petit nombre de lots contigus tel que **chaque couple de lots tienne dans le
budget** : deux articles quelconques se retrouvent ainsi toujours dans au moins un
appel, y compris éloignés. Le nombre d'appels croît vite (k lots → k(k-1)/2 appels),
d'où le plafond `MAX_APPELS_DETECTION` ; au-delà, le contrôle se déclare non effectué
(`note_perimetre`) plutôt que d'épuiser le quota. Avec une offre plus large, on monte
`MAX_CARACTERES_REQUETE` et le chemin normal (un appel) reprend sans autre changement.

**Limite dite à l'utilisateur** (détail du périmètre) : une contradiction qui met en
jeu TROIS clauses réparties dans trois lots différents n'est vue par aucun appel.

## Ce que le contrôle ne fait pas

- Il ne conclut pas que les statuts sont cohérents : « aucune contradiction
  signalée » n'est pas « aucune contradiction ».
- Il ne s'exécute pas sans règles chargées ni sans client LLM : il le dit par
  `note_perimetre`, pour ne pas passer pour « rien trouvé ».
- Une erreur du modèle (JSON invalide après nouvel essai) **remonte** : le runner
  déclare alors le contrôle `non_effectué`.

## Dette technique assumée

- `MAX_CARACTERES_REQUETE` est une constante calibrée à la main (≈ 3 caractères par
  jeton, mesuré sur un seul document) et non lue dans `llm_config.yaml` : à déplacer
  en config si on change de modèle ou d'offre.
- En mode « couples de lots », un même passage est relu dans plusieurs appels : plus
  de quota consommé, et un même conflit peut être trouvé dans un appel et pas dans un
  autre (le modèle n'est pas déterministe). Les doublons sont écartés par couple de blocs.
- Au plus `MAX_REPLIS` appels de repli par audit : au-delà, la contradiction est
  signalée sans proposition (mieux que d'épuiser le quota de l'organisation).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from agents.document_audit_agent.anomalie import (
    CIBLE_ARTICLE,
    CIBLE_DOCUMENT,
    CONFIANCE_FAIBLE,
    CONFIANCE_HAUTE,
    CONFIANCE_MOYENNE,
    CONFIANCES,
    FAMILLE_INT,
    GRAVITE_IMPORTANT,
    QUI_ENTREPRENEUR,
    SOURCE_LLM,
    Anomalie,
)
from agents.document_audit_agent.contexte_audit import BlocAudite, ContexteAudit
from agents.document_audit_agent.localisation import Emplacement, localiser
from agents.document_audit_agent.llm_commun import (
    VERSION_PROMPT_COMMUN,
    JugementLLM,
    ReponseLLMInvalide,
    appeler_json_cache,
    citation_retrouvee,
    cle_cache,
    construire_prompt_systeme,
    lire_jugement,
)

NOM = "contradictions_clauses"
LIBELLE = "Contradictions entre clauses"
CODE_CONTROLE = "C-11"

PLAFOND_CONFIANCE = CONFIANCE_MOYENNE
"""Jamais « haute » : une contradiction relevée par un modèle est un jugement sur un
texte, pas une garantie. Plafonné ici, pas seulement demandé dans le prompt."""
REGLES_QUI_ECARTENT = frozenset({"complementaire", "silence"})
"""Les clés qui disent « ce n'est pas une vraie contradiction ». Option A : le
constat est supprimé. Constante dans le code plutôt que colonne en base : deux
valeurs ; une colonne `type_regle` deviendrait utile si cette liste grossit."""
MAX_REPLIS = 5
"""Plafond d'appels de repli (contradictions sans règle applicable) par audit."""
MAX_CARACTERES_REQUETE = 18_000
"""Taille maximale (en caractères JSON) d'UNE requête de détection, hors consigne système
(≈ 2 000 caractères). Calibrage : un statuts de 51 blocs, ≈ 25 900 caractères au total,
a été refusé (413) à 8 506 jetons comptés par Groq pour une limite de 8 000 jetons par
minute (offre gratuite) : ≈ 3 caractères par jeton, à la limite. 18 000 + consigne reste
sous ≈ 6 700 jetons, avec de la marge pour la réponse. À monter avec une offre plus large :
un document qui tient alors dans le budget repart en un seul appel."""
MAX_APPELS_DETECTION = 10
"""Plafond d'appels de détection par audit en mode « couples de lots » : 5 lots = 10
appels. Au-delà, on déclare le contrôle non effectué plutôt que d'épuiser le quota."""
VERSION_PROMPT = f"c11-{VERSION_PROMPT_COMMUN}.3"
"""Monte à chaque modification des prompts ci-dessous : invalide le cache."""

_ROLE_DETECTION = (
    "Tu relis des statuts de société pour y trouver des CONTRADICTIONS : deux passages, "
    "dans au moins deux blocs différents, qui affirment des choses incompatibles sur le "
    "même point (une durée, un montant, une majorité, un nombre, une règle). Pour CHAQUE "
    "contradiction, donne : les passages en conflit (passages : liste d'au moins deux "
    "objets {id, citation}, où id est l'identifiant du bloc et citation la phrase "
    "recopiée MOT POUR MOT, sans rien modifier, depuis ce bloc), message_court (8 mots "
    "maximum), message (3 phrases maximum, en langage clair pour un entrepreneur non "
    "juriste : ce que dit chaque passage, sans conclure sur la validité du document), "
    "gravite (bloquant, important ou mineur), confiance (haute, moyenne ou faible), "
    "incertitude (ce qui pourrait te faire te tromper) et code_regle. Écris message_court, "
    "message et incertitude en FRANÇAIS, en phrases complètes. Dans message_court, "
    "message et incertitude, désigne chaque passage UNIQUEMENT par son numéro entre "
    "crochets : [1] pour le premier objet de ta liste passages, [2] pour le deuxième, etc. "
    "(exemple : « [1] fixe la durée à 99 ans, [2] à 50 ans »). Le code remplacera ces "
    "marqueurs par le vrai titre et la page : n'écris jamais l'identifiant d'un bloc, ni le "
    "mot « bloc », ni un titre toi-même. code_regle est "
    "l'une des clés de la liste « regles » si cette règle d'interprétation s'applique "
    "franchement à ce cas, sinon null. Attention : si deux clauses se complètent, ou si "
    "l'une ne dit simplement rien sur un point que l'autre traite, ce n'est PAS une "
    "contradiction : ne la signale pas, ou utilise la clé de règle correspondante. "
    "Compare des passages qui portent sur le même sujet ; une simple différence de "
    "formulation n'est pas une contradiction. Si tu hésites, ne signale pas. "
    'Réponds par {"contradictions": [{"passages": [{"id": <int>, "citation": <str>}, '
    '...], "message_court": ..., "message": ..., "gravite": ..., "confiance": ..., '
    '"incertitude": ..., "code_regle": <str ou null>}]}.'
)
_RE_IDENTIFIANT_BLOC = re.compile(r"\bbloc\s*\d+", re.IGNORECASE)
"""« bloc 28 » : un identifiant technique que l'entrepreneur ne verra jamais dans son
document. Le prompt l'interdit ; le code le vérifie (voir `_anomalie`)."""
_ROLE_REPLI = (
    "Deux passages de statuts se contredisent et aucune règle d'interprétation de la "
    "liste ne s'applique franchement. Propose, en texte libre (3 phrases maximum), ce que "
    "l'entrepreneur pourrait vérifier ou comment il pourrait accorder les deux passages. "
    "Tu proposes : tu ne tranches pas et tu ne conclus pas sur la validité du document. "
    'Réponds par {"proposition": <str>}.'
)


# ------------------------------------------------------------------ périmètre


def note_perimetre(contexte: ContexteAudit) -> str | None:
    """Ce que le contrôle n'a pas pu faire, dit au lieu de passer pour « rien »."""
    if contexte.document_type != "statuts":
        return None
    if not contexte.regles_conflict:
        return (
            "Aucune règle de résolution chargée : les contradictions entre clauses "
            "n'ont pas été vérifiées."
        )
    if contexte.appel_llm is None:
        return (
            "Aucun modèle de langage disponible pour ce contrôle : les contradictions "
            "entre clauses n'ont pas été vérifiées."
        )
    if planifier(contexte) is None:
        return (
            "Document trop long pour être relu en entier par le modèle de langage : les "
            "contradictions entre clauses n'ont pas été vérifiées."
        )
    return None


# ------------------------------------------------------------ phase 1 : détection


@dataclass
class Candidat:
    """Une contradiction dont les deux passages (au moins) sont prouvés."""

    passages: list[tuple[BlocAudite, str]]
    """`(bloc, citation vérifiée)`, dans l'ordre du document."""
    jugement: JugementLLM | None
    """`None` si le constat du modèle était inexploitable : le code en construit un."""
    code_regle: str | None
    ordres_modele: list[int] = field(default_factory=list)
    """Le bloc de chaque passage dans L'ORDRE DU MODÈLE (`[1]` = premier élément de sa
    liste `passages`). `passages` ci-dessus est trié dans l'ordre du document : sans cette
    liste, « [1] » ne pourrait plus être rattaché au bon passage."""


@dataclass
class ResultatDetection:
    candidats: list[Candidat] = field(default_factory=list)
    refuses: int = 0
    """Signalements du modèle écartés faute de preuve (citation introuvable, un seul
    bloc, identifiant inventé). Sans effet sur le rapport, mais dit."""
    appels: int = 1
    """Nombre d'appels de détection. Plus de 1 = mode « couples de lots » : le document
    était trop long pour un seul appel, et le rapport doit le dire."""


def _empreinte_regles(regles: list[dict]) -> str:
    brut = "|".join(
        f"{r['code_regle']}:{r['description_regle']}:{r['exemple']}" for r in regles
    )
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()[:12]


def _blocs_a_lire(contexte: ContexteAudit) -> list[BlocAudite]:
    return [b for b in contexte.blocs if (b.texte or "").strip()]


# --------------------------------------------- taille de la requête, plan d'appels

_SURCOUT_BLOC = 40
_SURCOUT_FIXE = 40
"""Caractères JSON autour d'un bloc (clés, guillemets, identifiant, virgule), et autour
de l'ensemble (clés `blocs` et `regles`). Volontairement un peu trop grands : mieux vaut
surestimer la requête que la voir refusée par le fournisseur."""


def _taille_bloc(bloc: BlocAudite) -> int:
    return len(bloc.texte or "") + len(bloc.titre or "") + _SURCOUT_BLOC


def _taille_fixe(regles: list[dict]) -> int:
    """Ce que pèse toute requête, quels que soient les blocs : les règles et l'enveloppe."""
    return len(json.dumps(_regles_pour_requete(regles), ensure_ascii=False)) + _SURCOUT_FIXE


def _regles_pour_requete(regles: list[dict]) -> list[dict]:
    return [
        {"code_regle": r["code_regle"], "description_regle": r["description_regle"],
         "exemple": r["exemple"]}
        for r in regles
    ]


def construire_requete(blocs: list[BlocAudite], regles: list[dict]) -> str:
    """Le message utilisateur d'un appel de détection. Public : la validation sur
    documents réels en mesure la taille."""
    return json.dumps(
        {
            "blocs": [{"id": b.ordre, "titre": b.titre, "texte": b.texte} for b in blocs],
            "regles": _regles_pour_requete(regles),
        },
        ensure_ascii=False,
    )


def _decouper(blocs: list[BlocAudite], k: int) -> list[list[BlocAudite]]:
    """`k` lots CONTIGUS de taille voisine (jamais de réordonnancement : un lot reste
    une plage du document). Un bloc énorme peut faire disparaître un lot : on le rend
    tel quel, `planifier` regarde ce qui reste."""
    tailles = [_taille_bloc(b) for b in blocs]
    cible = sum(tailles) / k
    lots: list[list[BlocAudite]] = [[] for _ in range(k)]
    avant = 0
    for bloc, taille in zip(blocs, tailles):
        lots[min(k - 1, int((avant + taille / 2) / cible))].append(bloc)
        avant += taille
    return [lot for lot in lots if lot]


def planifier(contexte: ContexteAudit) -> list[list[BlocAudite]] | None:
    """Les groupes de blocs à envoyer, un par appel de détection.

    - le document tient dans `MAX_CARACTERES_REQUETE` : UN groupe, tous les blocs ;
    - sinon le plus petit nombre de lots tel que chaque COUPLE de lots tienne dans le
      budget : un groupe par couple, dans l'ordre du document ;
    - `None` si aucun découpage ne tient dans `MAX_APPELS_DETECTION` appels (ou si un
      seul bloc dépasse le budget) : le contrôle ne peut pas lire ce document.

    Pur, sans appel au modèle : `note_perimetre` s'en sert avant toute dépense."""
    blocs = _blocs_a_lire(contexte)
    fixe = _taille_fixe(contexte.regles_conflict)
    if sum(_taille_bloc(b) for b in blocs) + fixe <= MAX_CARACTERES_REQUETE or len(blocs) < 2:
        return [blocs]
    k = 2
    while k * (k - 1) // 2 <= MAX_APPELS_DETECTION:
        lots = _decouper(blocs, k)
        if len(lots) >= 2:
            tailles = [sum(_taille_bloc(b) for b in lot) for lot in lots]
            couples = [(i, j) for i in range(len(lots)) for j in range(i + 1, len(lots))]
            if all(tailles[i] + tailles[j] + fixe <= MAX_CARACTERES_REQUETE for i, j in couples):
                return [lots[i] + lots[j] for i, j in couples]
        k += 1
    return None


def _lire_contradictions(
    brut: object,
    blocs: list[BlocAudite],
    resultat: ResultatDetection,
    vues: set[frozenset[int]],
) -> None:
    """Valide la réponse du modèle pour UN appel et ajoute à `resultat` ce qui est
    prouvé. `blocs` : ceux envoyés dans CET appel — un identifiant d'un autre groupe
    est un identifiant inventé. `vues` : les couples de blocs déjà retenus, tous
    appels confondus (un même couple apparaît dans plusieurs couples de lots)."""
    if not isinstance(brut, dict) or not isinstance(brut.get("contradictions"), list):
        raise ReponseLLMInvalide("réponse de détection : clé 'contradictions' absente")
    par_id = {b.ordre: b for b in blocs}
    for entree in brut["contradictions"]:
        prouve = _passages_prouves(entree, par_id)
        if prouve is None:
            resultat.refuses += 1
            continue
        passages, ordres_modele = prouve
        paire = frozenset(b.ordre for b, _ in passages)
        if paire in vues:
            continue  # le même rapprochement signalé deux fois : un seul constat
        vues.add(paire)
        try:
            jugement = lire_jugement(entree)
        except ReponseLLMInvalide:
            jugement = None  # on garde la contradiction prouvée, le texte sera neutre
        code = entree.get("code_regle")
        resultat.candidats.append(
            Candidat(passages, jugement, code if isinstance(code, str) else None, ordres_modele)
        )


def _passages_prouves(entree: object, par_id: dict[int, BlocAudite]):
    """`([(bloc, citation)] dans l'ordre du document, [ordre de bloc] dans l'ordre du
    modèle)` si au moins deux blocs différents sont prouvés par une citation retrouvée
    dans LEUR texte, sinon `None` : un seul passage faux fait tomber toute la
    contradiction. La seconde liste garde une entrée par élément de la liste du modèle
    (doublons compris) : c'est elle qui donne son sens à « [n] »."""
    if not isinstance(entree, dict) or not isinstance(entree.get("passages"), list):
        return None
    par_bloc: dict[int, tuple[BlocAudite, str]] = {}
    ordres_modele: list[int] = []
    for p in entree["passages"]:
        if not isinstance(p, dict) or p.get("id") not in par_id:
            return None  # identifiant inventé : on ne devine pas lequel était visé
        bloc = par_id[p["id"]]
        if not citation_retrouvee(p.get("citation"), [bloc.texte or ""]):
            return None
        par_bloc.setdefault(bloc.ordre, (bloc, p["citation"]))
        ordres_modele.append(bloc.ordre)
    if len(par_bloc) < 2:
        return None
    return sorted(par_bloc.values(), key=lambda couple: couple[0].ordre), ordres_modele


def detecter(contexte: ContexteAudit) -> ResultatDetection:
    """Phase 1 seule : le ou les appels, la mise en cache et la vérification des
    citations. Public pour que la validation sur documents réels montre ce que le
    modèle a trouvé, y compris ce que le code a refusé.

    Un seul appel si le document tient dans le budget (clé de cache `document:…`,
    inchangée) ; sinon un appel par couple de lots (`planifier`), chaque réponse étant
    validée contre les seuls blocs de CET appel."""
    if len(_blocs_a_lire(contexte)) < 2:
        return ResultatDetection()
    plan = planifier(contexte)
    if plan is None:
        raise ValueError("document trop long : `note_perimetre` aurait dû écarter ce contrôle")
    regles = contexte.regles_conflict
    empreinte = _empreinte_regles(regles)
    resultat = ResultatDetection(appels=len(plan))
    vues: set[frozenset[int]] = set()
    for numero, groupe in enumerate(plan, start=1):
        if len(plan) == 1:
            identifiant = f"document:{empreinte}"
        else:
            ordres = ",".join(str(b.ordre) for b in groupe)
            identifiant = f"groupe:{hashlib.sha256(ordres.encode('utf-8')).hexdigest()[:12]}:{empreinte}"
        cle = cle_cache(contexte.document_version_id, identifiant, VERSION_PROMPT)
        brut = appeler_json_cache(
            contexte.appel_llm, contexte.cache_llm, cle,
            construire_prompt_systeme(_ROLE_DETECTION), construire_requete(groupe, regles),
        )
        _lire_contradictions(brut, groupe, resultat, vues)
        contexte.avancer(numero, len(plan))
    return resultat


# ------------------------------------------------ phases 2 et 3 : localiser, résoudre


def _cible(bloc: BlocAudite, emplacement: Emplacement) -> dict:
    """Le triplet `{cible_type, cible, cible_libelle}` d'un bloc, calculé par le code. Le
    libellé est celui de `localisation` : titre imprimé, article parent, page (comptée à
    partir de 1 — `page_debut` du bloc, lui, part de 0)."""
    libelle = emplacement.libelle()
    if bloc.code_section:
        return {"cible_type": CIBLE_ARTICLE, "cible": bloc.code_section, "cible_libelle": libelle}
    return {"cible_type": CIBLE_DOCUMENT, "cible": None, "cible_libelle": libelle}


def _texte_regle(regle: dict) -> str:
    """Ce que lit l'utilisateur : la règle telle qu'écrite en base, jamais reformulée."""
    base = regle.get("base_legale")
    return f"{regle['description_regle']} (Base : {base}.)" if base else regle["description_regle"]


def _proposer(contexte: ContexteAudit, candidat: Candidat, empreinte: str) -> str | None:
    """Le repli : une proposition libre pour UNE contradiction sans règle applicable.
    `None` si le modèle ne rend rien d'exploitable (la contradiction reste signalée)."""
    passages = [
        {"article": b.titre or b.libelle, "citation": citation}
        for b, citation in candidat.passages
    ]
    utilisateur = json.dumps({"passages_en_conflit": passages}, ensure_ascii=False)
    identite = hashlib.sha256(
        "|".join(f"{b.ordre}:{c}" for b, c in candidat.passages).encode("utf-8")
    ).hexdigest()[:12]
    cle = cle_cache(contexte.document_version_id, f"repli:{identite}:{empreinte}", VERSION_PROMPT)
    brut = appeler_json_cache(
        contexte.appel_llm, contexte.cache_llm, cle,
        construire_prompt_systeme(_ROLE_REPLI), utilisateur,
    )
    proposition = brut.get("proposition") if isinstance(brut, dict) else None
    return proposition.strip() if isinstance(proposition, str) and proposition.strip() else None


_RANG = {CONFIANCE_FAIBLE: 0, CONFIANCE_MOYENNE: 1, CONFIANCE_HAUTE: 2}


def _confiance(du_modele: str | None, plafond: str) -> str:
    """Le plus bas de ce que dit le modèle et du plafond du cas — jamais « haute »."""
    voulue = du_modele if du_modele in CONFIANCES else CONFIANCE_FAIBLE
    return min((voulue, plafond), key=_RANG.__getitem__)


_RE_MARQUEUR = re.compile(r"\[(\d+)\]")
_ORDINAUX = ("le premier passage", "le second passage", "le troisième passage",
             "le quatrième passage")


def _noms_des_marqueurs(
    candidat: Candidat, emplacements: list[Emplacement]
) -> tuple[dict[int, str], dict[int, str]]:
    """`(noms courts, noms longs)` : `n` → ce qui remplace « [n] ».

    - court (pour `message_court`, 8 mots) : le titre imprimé du bloc, ou « le premier
      passage », « le second passage » (dans l'ordre du DOCUMENT, comme `cible`) si ce
      titre est vide ;
    - long (pour `message` et `incertitude`) : article › clause et page, comme `cible_libelle`.
    Un `n` hors de la liste du modèle n'a pas de nom : `_substituer` le refuse."""
    index = {b.ordre: i for i, (b, _) in enumerate(candidat.passages)}
    courts: dict[int, str] = {}
    longs: dict[int, str] = {}
    for n, ordre in enumerate(candidat.ordres_modele, start=1):
        i = index.get(ordre)
        if i is None:
            continue
        ordinal = _ORDINAUX[i] if i < len(_ORDINAUX) else "un autre passage"
        courts[n] = (candidat.passages[i][0].titre or "").strip() or ordinal
        longs[n] = emplacements[i].libelle() or ordinal
    return courts, longs


def _substituer(texte: str, noms: dict[int, str]) -> str | None:
    """Remplace chaque « [n] » par son nom. `None` si un marqueur n'a pas de nom (le
    modèle a écrit « [3] » pour une liste de deux passages) : on ne devine pas lequel il
    visait, l'appelant met le texte neutre."""
    inconnu = False

    def remplacer(m: re.Match) -> str:
        nonlocal inconnu
        nom = noms.get(int(m.group(1)))
        if nom is None:
            inconnu = True
            return m.group(0)
        return nom

    resultat = _RE_MARQUEUR.sub(remplacer, texte)
    if inconnu:
        return None
    return resultat[:1].upper() + resultat[1:]


def _anomalie(
    candidat: Candidat,
    regle: dict | None,
    proposition: str | None,
    emplacements: list[Emplacement],
) -> Anomalie:
    principal, *autres = (
        _cible(b, e) for (b, _), e in zip(candidat.passages, emplacements)
    )
    libelles = [c["cible_libelle"] for c in (principal, *autres)]
    j = candidat.jugement
    court = message = incertitude_modele = None
    if j is not None and len(j.message_court.split()) <= 8:
        # 8 mots comptés sur le texte BRUT du modèle (un marqueur = un mot) : une fois
        # remplacé par un titre, le texte est plus long, ce n'est pas la faute du modèle.
        courts, longs = _noms_des_marqueurs(candidat, emplacements)
        court = _substituer(j.message_court, courts)
        message = _substituer(j.message, longs)
    if j is not None and j.incertitude:
        incertitude_modele = _substituer(j.incertitude, _noms_des_marqueurs(candidat, emplacements)[1])
    plafond = PLAFOND_CONFIANCE if regle is not None else CONFIANCE_FAIBLE
    gravite = j.gravite if j else GRAVITE_IMPORTANT
    confiance = _confiance(j.confiance if j else None, plafond)
    incertitude = incertitude_modele or (
        "Contradiction relevée par un modèle de langage sur le texte fourni : "
        "à vérifier en relisant les passages cités."
    )
    anomalie = Anomalie(
        code="contradiction_clauses",
        message_court=court if court and message else "Deux clauses semblent se contredire",
        message=message if court and message else _message_neutre(libelles),
        gravite=gravite,
        cible_libelle=principal["cible_libelle"],
        cible_type=principal["cible_type"],
        cible=principal["cible"],
        cibles_additionnelles=autres,
        base_legale=regle.get("base_legale") if regle else None,
        regle_resolution=_texte_regle(regle) if regle else proposition,
        qui_intervient=QUI_ENTREPRENEUR,
        code_controle=CODE_CONTROLE,
        famille=FAMILLE_INT,
        source=SOURCE_LLM,
        confiance=confiance,
        incertitude=incertitude,
        notes=[e.note() for e in emplacements],
    )
    if (
        anomalie.a_un_verdict()
        or _RE_IDENTIFIANT_BLOC.search(f"{anomalie.message_court} {anomalie.message}")
    ):
        # Le texte du modèle viole une règle du rapport (verdict, identifiant technique) :
        # le code en met un neutre, il ne perd pas la contradiction (elle est prouvée par ses citations). Choix simple plutôt que réécrire « bloc 28 »
        # en titre par expression régulière : les tournures du modèle varient trop.
        anomalie.message_court = "Deux clauses semblent se contredire"
        anomalie.message = _message_neutre(libelles)
    return anomalie


LONGUEUR_MAX_CHAMP = 255
"""Taille de la colonne `document_audit_anomalies.champ` (`String(255)`). Dette : copiée à la
main ici, à relire si la colonne change."""


def _champ_distinctif(anomalie: Anomalie, deja: set[tuple[str | None, str]]) -> str:
    """Le `champ` de l'anomalie : « En conflit avec : <autres passages> ».

    Pourquoi : la base impose `UNIQUE (audit_id, code, cible, champ)` avec
    `NULLS NOT DISTINCT` (migration `c3e7a91b4d25`). Deux contradictions qui partent du même
    article (même `cible`) et sans `champ` se heurtaient : violation d'unicité, donc audit
    entier en échec avec zéro anomalie. Le `champ` distingue les couples.

    Tronqué à la taille de la colonne ; si deux couples donnent encore le même libellé, un
    suffixe « (2) », « (3) » les sépare. `deja` : les `(cible, champ)` déjà pris dans ce
    rapport, rempli ici."""
    autres = " ; ".join(c.get("cible_libelle") or "autre passage"
                        for c in (anomalie.cibles_additionnelles or []))
    base = f"En conflit avec : {autres}"
    champ = base[:LONGUEUR_MAX_CHAMP]
    n = 1
    while (anomalie.cible, champ) in deja:
        n += 1
        suffixe = f" ({n})"
        champ = base[: LONGUEUR_MAX_CHAMP - len(suffixe)] + suffixe
    deja.add((anomalie.cible, champ))
    return champ


def _message_neutre(libelles: list[str]) -> str:
    return (
        "Les passages suivants semblent dire des choses différentes sur le même point : "
        + " ; ".join(libelles)
        + ". Relisez-les ensemble."
    )


def _detail(ecartes: int, refuses: int, appels: int) -> str | None:
    """Ce que le contrôle n'a pas montré, ou n'a pas pu voir : dit, jamais caché."""
    morceaux = []
    if appels > 1:
        morceaux.append(
            f"Document trop long pour un seul appel au modèle : lu en {appels} appels, "
            "chacun sur deux lots de clauses, de sorte que deux clauses quelconques "
            "soient comparées ensemble. Une contradiction qui met en jeu trois clauses "
            "réparties dans trois lots différents n'est pas détectée"
        )
    if ecartes:
        morceaux.append(
            f"{ecartes} rapprochement(s) écarté(s) : les clauses se complètent ou l'une "
            "est silencieuse, ce n'est pas une contradiction"
        )
    if refuses:
        morceaux.append(
            f"{refuses} signalement(s) du modèle écarté(s) faute de citation vérifiable"
        )
    return " ; ".join(morceaux) + "." if morceaux else None


def executer(contexte: ContexteAudit, precedents: list[Anomalie] | None = None) -> list[Anomalie]:
    contexte.details_controles.pop(CODE_CONTROLE, None)
    if contexte.document_type != "statuts" or note_perimetre(contexte):
        return []

    detection = detecter(contexte)
    regles = {r["code_regle"]: r for r in contexte.regles_conflict}
    empreinte = _empreinte_regles(contexte.regles_conflict)
    anomalies: list[Anomalie] = []
    pages = getattr(contexte.instance, "pages", None) or []
    ecartes = 0
    replis = 0
    champs_pris: set[tuple[str | None, str]] = set()
    for candidat in detection.candidats:
        regle = regles.get(candidat.code_regle) if candidat.code_regle else None
        if regle is not None and regle["code_regle"] in REGLES_QUI_ECARTENT:
            ecartes += 1  # option A : le modèle dit lui-même « pas une contradiction »
            continue
        proposition = None
        if regle is None and replis < MAX_REPLIS:
            replis += 1
            try:
                proposition = _proposer(contexte, candidat, empreinte)
            except ReponseLLMInvalide:
                proposition = None  # le repli est un bonus : on garde la contradiction
        emplacements = [
            localiser(contexte.blocs, pages, bloc, citation) for bloc, citation in candidat.passages
        ]
        anomalie = _anomalie(candidat, regle, proposition, emplacements)
        anomalie.champ = _champ_distinctif(anomalie, champs_pris)
        anomalies.append(anomalie)

    detail = _detail(ecartes, detection.refuses, detection.appels)
    if detail:
        contexte.details_controles[CODE_CONTROLE] = detail
    return anomalies
