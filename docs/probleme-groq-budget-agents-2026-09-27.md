# Problème Groq — 429 en cascade sur les agents de conformité (27/09/2026)

> **État : diagnostiqué en totalité, corrigé puis reverté sur demande de l'utilisateur.**
> **Correctif disponible : 1 ligne. Non appliqué.**
> **Bloquant : le diagnostic RGPD et SecNumCloud sont inutilisables.**

Ce document décrit un problème rencontré sur `POST /projects/{id}/rgpd/diagnostic` (HTTP 502), reproduit et mesuré le 27/09/2026. Il est autonome : tout ce qui suit est vérifiable sans autre contexte.

---

## 1. Symptôme

La page conformité de l'entrepreneur affiche :

```
Le calcul des obligations a échoué, réessayez dans quelques instants.
```

Côté serveur, sur le diagnostic RGPD :

```
POST /projects/8443a526-.../rgpd/diagnostic HTTP/1.1 502 Bad Gateway
```

Le même 502 s'est produit deux fois, à 8h d'intervalle environ, sur le même code inchangé.

---

## 2. Mesure — le point de départ

Cinq appels API, un par clé, requête minimale (`max_tokens=1`). Ce sont les en-têtes de quota renvoyés par l'API Groq qui ont résolu l'affaire :

| Clé | HTTP | `limit-requests` | `limit-tokens` | `remaining-tokens` | `reset-tokens` |
|---|---|---|---|---|---|
| `...sexLdU` | 200 | 1000 /min | **8000 /min** | 7927 | 547 ms |
| `...D8krfN` | 200 | 1000 /min | **8000 /min** | 7927 | 547 ms |
| `...HOloFG` | 200 | 1000 /min | **8000 /min** | 7927 | 547 ms |
| `...o8EVLq` | 200 | 1000 /min | **8000 /min** | 7927 | 547 ms |
| `...dwcBvM` | 200 | 1000 /min | **8000 /min** | 7927 | 547 ms |

Deux constats décisifs :

1. **Les 5 clés sont saines.** Budget plein, aucune clé morte. Le problème n'est pas la configuration.
2. **Le plafond est en TOKENS, pas en requêtes.** 1000 requêtes/minute sont autorisées ; un diagnostic complet en fait ~20. La limite biting est de **8000 tokens/minute**, et la fenêtre **se libère toute seule en ~0,5 seconde**.

Conséquence arithmétique : à ~2400 tokens par appel de l'agent, **une clé ne supporte que 3 à 5 appels avant de renvoyer 429**.

### Reproduire la mesure

```powershell
$env:PYTHONIOENCODING="utf-8"
.\backend\venv\Scripts\python.exe -c @"
import httpx
from dotenv import load_dotenv
load_dotenv('backend/.env', override=True)
import sys; sys.path.insert(0, '.')
from agents.shared.groq_runtime.key_pool import get_groq_api_keys

for i, k in enumerate(get_groq_api_keys(), 1):
    r = httpx.post('https://api.groq.com/openai/v1/chat/completions',
        json={'model': 'openai/gpt-oss-120b', 'messages': [{'role': 'user', 'content': 'ping'}], 'max_tokens': 1},
        headers={'Authorization': f'Bearer {k}'}, timeout=30.0)
    print(f'[{i}] HTTP {r.status_code}', {h: v for h, v in r.headers.items() if 'ratelimit' in h.lower()})
"@
```

---

## 3. Cause racine n°1 — le retry rejoue l'agent entier depuis zéro

`agents/shared/groq_runtime/react_agent_runner.py:208-245` (`_invoke_with_rotation`) :

```python
for _ in range(pool.size):              # 5 itérations = 5 clés
    api_key = pool.acquire()
    llm = llm_class(..., api_key=api_key, max_retries=0)   # ← ligne 225
    agent = create_react_agent(...)     # ← agent RECONSTRUIT
    try:
        state = _invoke_agent(agent, messages, recursion_limit)   # ← depuis le message initial
    except Exception as exc:
        if _is_rate_limit_error(exc):
            pool.cooldown(api_key)
            continue                    # ← REPLAY : tout le travail est perdu
```

`max_retries=0` désactive le retry du SDK. Un 429 remonte donc immédiatement en exception, et le `continue` reconstruit l'agent et **relance la boucle ReAct depuis la première question**.

Ce n'est pas une hypothèse : les doublons du log de production le prouvent. Sur le run de 11h19 du 27/09, les mêmes outils reviennent 3 à 5 fois chacun :

```
11:19:48  rechercher_corpus_reglementaire(domaine='rgpd', requete='données sensibles consentement explicite RGPD')
11:19:55  rechercher_corpus_reglementaire(domaine='rgpd', requete='registre des traitements base légale RGPD')
11:20:01  lire_profil_projet()
11:20:03  rechercher_corpus_reglementaire(domaine='rgpd', requete='registre des traitements base légale RGPD')
11:20:05  lire_profil_projet()
11:20:07  rechercher_corpus_reglementaire(domaine='rgpd', requete='registre des traitements base légale RGPD')
...
```

**Cinq 429 = cinq reconstructions d'agent = cinq replays.** Boucle de la mort : chaque 429 brûle une clé *et* des tokens, ce qui rapproche encore le plafond, donc le 429 suivant arrive plus vite. Le run ne peut pas converger, et la 6ᵉ tentative n'existe pas (`for _ in range(pool.size)`) → `ReactAgentError` → `RgpdAgentError` → 502.

### Pourquoi `max_retries=0` avait été mis

Le commentaire du 22/09/2026 (`l.210-224`) explique que le SDK absorbait les 429 avec ses propres attentes (jusqu'à 45-46 s constatées) sur la même clé, et que la rotation de clés ne se déclenchait donc jamais. **Ce diagnostic était juste à l'époque** — mais il partait de l'hypothèse qu'un 429 méritait une rotation de clé, ce que la mesure du §2 invalide : le 429 dure moins d'une seconde, la clé n'est pas « épuisée », la fenêtre de tokens va se vider toute seule.

---

## 4. Correctif testé — 1 ligne — puis reverté

```python
# agents/shared/groq_runtime/react_agent_runner.py:225
-    llm = llm_class(model=model, temperature=temperature, api_key=api_key, max_retries=0)
+    llm = llm_class(model=model, temperature=temperature, api_key=api_key, max_retries=3)
```

Le SDK lit `x-ratelimit-reset-tokens` et attend ~0,5 s avant de rejouer **le même appel**, qui passe. L'étape est franchie, le raisonnement continue. La rotation de clés reste le filet pour une clé réellement morte (coût : ~2 s).

**Aucune autre modification** : pas de changement de prompt, de modèle, d'outils, de température, de format de sortie, ni de base de données. Un seul fichier, une seule ligne de code.

### Résultats mesurés

6 agents de conformité, projet `8443a526-...`, aucune écriture en base (transaction annulée + comptage des lignes de 8 tables avant/après : 0 modification).

| Agent | Avant | Après correctif | 429 absorbés | Verdict |
|---|---|---|---|---|
| `rgpd` | 21 appels, 5×429, **502** | 12 appels, 4×429 | 4 | ❌ `Recursion limit of 15` |
| `secnumcloud` | ~21 appels, **502** | 13 appels, 5×429 | 5 | ❌ `Recursion limit of 15` |
| `ai_act` | — | 5 appels, 1×429 | 1 | ✅ 3 sources |
| `fintech` | — | 4 appels, 0×429 | 0 | ✅ 3 sources |
| `healthtech` | — | 4 appels, 0×429 | 0 | ✅ 3 sources |
| `sector` | — | 17 appels, 8×429 | 8 | ⚠️ **0 source consultée** |

**Bilan : le correctif fonctionne.** Les 18 « 429 » ne sont plus mortels, le pool n'est plus épuisé, plus aucun 502. Les agents qui convergent le font en 4-5 appels, pas 16.

> **Reverté sur demande de l'utilisateur le 27/09/2026.** `git checkout -- agents/shared/groq_runtime/react_agent_runner.py`. La ligne est de nouveau à `max_retries=0`, le code est dans son état d'origine.

---

## 5. Cause racine n°2 — révélée par le correctif, jamais diagnostiquée jusqu'ici

En absorbant les 429, le correctif a permis à deux agents d'aller plus loin que jamais. Ils meurent alors sur :

```
Recursion limit of 15 reached without hitting a stop condition
```

`recursion_limit=15` est fixé dans `agents/compliance_agent/rgpd_service.py:109` et `secnumcloud_service.py`. **Ce défaut n'est pas causé par le correctif : il était masqué.** Avant, l'agent 429-ait jusqu'à épuiser les 5 clés et renvoyait 502 ; l'erreur de récursion n'était jamais atteinte.

### Le symptôme racine : `tool_use_failed`

En début de run, avant même le premier agent :

```
Error code: 400 - {'error': {'message': 'Tool choice is required, but model did not call a tool',
                             'type': 'invalid_request_error',
                             'code': 'tool_use_failed',
                             'failed_generation': '**Secteur détecté** : aucun
                                                    **Justification** : Le projet se positionne
                                                    comme une legaltech...'}}
```

Le modèle **écrit sa réponse finale en texte brut** au lieu d'appeler un tool. Groq le refuse en 400. Le code le détecte (`_is_tool_use_error`, `react_agent_runner.py:133`), retente 3 fois sans délai, échoue, et **l'agent continue de boucler** au lieu de conclure.

C'est la « rate de tool-calling du modèle » déjà signalée le 22/09/2026 dans les commentaires de `react_agent_runner.py:121-129` — donc un défaut connu, jamais traité à la racine.

Le cas `sector` en est la démonstration : **17 appels, « 0 source(s) vue(s) »**. Il n'a jamais cherché dans le corpus, il a répondu « aucun » en texte, et c'est passé pour un succès.

---

## 6. État par agent

| Agent | Endpoint | État |
|---|---|---|
| `compliance_agent_rgpd` | `POST /rgpd/diagnostic` | ❌ boucle, `Recursion limit` |
| `compliance_agent_secnumcloud` | `POST /certification/secnumcloud/diagnostic` | ❌ boucle, `Recursion limit` |
| `compliance_agent_sector_detection` | `POST /sector/detection` | ⚠️ répond, mais sans consulter le corpus |
| `compliance_agent_ai_act` | `POST /ai-act/diagnostic` | ✅ |
| `compliance_agent_fintech_gap` | `POST /sector/fintech/gap-analysis` | ✅ |
| `compliance_agent_healthtech_gap` | `POST /sector/healthtech/gap-analysis/{chapitre}` | ✅ |
| `copilot_orchestrator` | `POST /copilot/*` | non testé, même moteur |
| `administrative_agent` | — | non testé, même moteur |
| agents `matching` | — | protégés par `_PACING_SECONDS = 25`, jamais de 429 |

L'interface déclenche **un seul agent par clic** (vérifié dans le frontend : les `Promise.all` des pages conformité ne contiennent que des GET de lecture, aucun POST de diagnostic groupé). Il n'y a pas de problème de fan-out.

---

## 7. Ce qui reste à faire

### Option A — Contourner la boucle (rapide, ~2 lignes)

| Fichier | Changement |
|---|---|
| `agents/compliance_agent/rgpd_service.py:109` | `recursion_limit=15` → `25` |
| `agents/compliance_agent/secnumcloud_service.py` | idem |
| `backend/entrepreneur/services/compliance_agent_tools_service.py:150-169` | cache `(domaine, requête) → résultat` dans la fermeture `rechercher_corpus_reglementaire` |

Logique : le cache supprime les recherches en doublon (5× `registre des traitements` → 1), la limite allongée laisse l'agent terminer. Complémentaires, pas un pansement.

**Limite connue :** cela ne traite pas la cause du `tool_use_failed`. L'agent peut continuer à boucler en *changeant* de requête à chaque tour, auquel cas il atteint 25 et échoue autrement.

### Option B — Traiter la cause racine (plus long, issue moins certaine)

`tool_use_failed` sur `openai/gpt-oss-120b` : prompts, `strict` du structured output, ou modelo de repli. Cela demanderait de l'expérimentation sur les prompts, avec le risque de dégrader la qualité des réponses.

### Option C — Plus de clés Groq (contournement)

Le plafond est de 8000 tokens/min **par clé**, donc chaque compte supplémentaire apporte réellement +8000 tokens/min. C'est utile, mais ça ne traite ni le replay (3× les tokens pour rien) ni la boucle. À réserver au cas où A et B échouent tous les deux.

---

## 8. Pièges à ne pas refaire

**Le quota Groq est-il partagé par organisation ?** — Question laissée ouverte pendant des heures, résolue en 30 secondes par les en-têtes `x-ratelimit-*`. **Toujours mesurer avant de conclure sur un quota.** Le repo contenait une citation de la doc Groq (« Rate limits apply at the organization level ») dans `backend/matching/services/chercheur_matching_tools_service.py:76`, reprise de conclusion en conclusion — et elle a senduite à induire en erreur, alors que la mesure montrait autre chose.

**Un 2xx traité comme une erreur fatale.** `202` d'EUR-Lex traité comme un échec (cf. `docs/recap-correctifs-base-dev-2026-09-26.md` §7 bis) et ici un 429 temporaire traité comme un échec *de la requête entière*. Dans les deux cas, la réponse n'était pas fatale, seulement temporaire.

**Réutiliser une citation de documentation comme preuve.** Le nom d'une variable d'environnement est une preuve ; une ligne de commentaire dans le code ne l'est pas.

---

## 9. Variables d'environnement concernées

`backend/.env` :

| Variable | Valeur | Qui la lit |
|---|---|---|
| `GROQ_API_KEY` | 1 clé | **presque tout** — voir ci-dessous |
| `GROQ_API_KEYS` | 5 entrées, **4 valeurs uniques** (1 doublon) | uniquement `key_pool.py` |

`agents/shared/groq_runtime/key_pool.py:34-42` fusionne les deux et déduplique → `pool.size == 5`.

### La majorité des appelants ignorent le pool

Le pool n'est lu que par `react_agent_runner.py` (les agents ReAct). **Partout ailleurs, le code lit `GROQ_API_KEY` en dur** :

| Fichier | Ligne |
|---|---|
| `agents/compliance_agent/rgpd_service.py` | 121 |
| `backend/chercheur/services/llm_client.py` | 28 |
| `agents/shared/document_processing/llm_extraction/llm_service.py` | 25 |
| `agents/shared/document_processing/vlm_extraction/vlm_service.py` | 30 |
| `agents/contract_agent/` (4 fichiers) | 36, 42, 44, 52 |
| `agents/ingestion/legal_text_structuring_service*.py` (4 fichiers) | 56, 60, 61, 62 |
| `agents/agent_pacte_fondateur/pacte_fondateur_copilot_agent.py` | 109 |

Le cas le plus vicieux : `rgpd_service.py:121` est **le pipeline AIPD du même module que le diagnostic RGPD**. Si `GROQ_API_KEY` est changée pour une clé morte, tout le reste continue de fonctionner et seul l'AIPD échoue.
