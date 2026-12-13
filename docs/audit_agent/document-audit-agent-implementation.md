# Spécification d'implémentation — `document_audit_agent`

Ce document liste uniquement **ce qui reste à construire ou modifier**. Il ne contient ni narratif, ni justification, ni historique de décision — ça reste dans `claude/document-audit-agent-specification.md`, qui fait référence pour le *pourquoi*. Ce fichier-ci répond uniquement à *quoi construire*.

Le découpage en phases (collecte / tools / frontend+backend) n'est pas fait ici — c'est la suite, une fois ce contenu validé.

---

## 0. Règles à respecter dans toute l'implémentation

Rappel condensé — à respecter par tout code nouveau ou modifié dans cet incrément, sans exception :

1. Jamais conclure "complet" — toujours une énumération vérifiable.
2. Le périmètre du contrôle (ce qui a tourné / pas tourné) est toujours affiché.
3. `source` (code|llm) et `confiance` toujours visibles sur chaque anomalie.
4. Bouton "Signaler une erreur" sur chaque anomalie.
5. **Le texte comparé vient toujours de `BlocAudit` (extraction PDF, Section 3), jamais de `document_generation_variable_values`/`document_generation_sessions`/un template.**
6. Reproductibilité : même `document_version_id` audité deux fois → mêmes anomalies. Tout contrôle LLM doit être caché (clé incluant `version_prompt`).
7. Bloc non localisé (`trouve_dans_pdf=false`) → tout contrôle qui en dépend est marqué "non exécuté", jamais exécuté avec une valeur par défaut.
8. Chaque audit crée une nouvelle ligne `document_audits` — aucune n'est jamais écrasée.
9. Registre de langage : destiné à l'entrepreneur, jamais à un juriste.
10. L'agent ne génère, ne réécrit et n'applique jamais une correction automatiquement. Toute proposition reste un texte explicatif.
11. LEG ne concerne jamais le pacte de fondateurs, structurellement (aucune obligation légale de contenu).
12. Tout contrôle lié à `company_officers`/dirigeants ne concerne jamais le pacte (`company_officers` n'est utilisé que par les statuts).

---

## 1. Modèle de données en mémoire — `anomalie.py`

- Ajouter un champ `famille: Literal["INT", "OBS", "LEG"]` à `Anomalie`, obligatoire, renseigné explicitement à la construction de **chaque** anomalie — y compris dans les tools existants qui mélangent aujourd'hui plusieurs familles sans le dire.

---

## 2. Migrations base de données

### 2.1 `document_audits`

- Retirer la contrainte `UniqueConstraint("document_version_id")`.

### 2.2 `document_audit_anomalies`

Ajouter 3 colonnes :

| Colonne | Type | Nullable | Rôle |
|---|---|---|---|
| `famille` | enum/string (`INT`/`OBS`/`LEG`) | non | Famille de l'anomalie |
| `cibles_additionnelles` | JSONB (liste) | oui | Blocs en conflit en plus du bloc principal (`cible`) — utilisé par INT-3 |
| `valeur_vivante` | string/text | oui | Valeur actuelle du profil, séparée de `valeur_actuelle` (valeur imprimée/figée) — utilisé par OBS |

---

## 3. Tools existants — modifications

### 3.1 `coherence_capital.py`

- Retirer la comparaison OBS `capital_divergent` (migre en 3.2).
- Le fichier garde uniquement ses checks INT-1 : présence du capital dans le texte imprimé (`capital_non_imprime`, `capital_verification_impossible`), `capital_non_renseigne` (gravité `bloquant`, famille INT).
- Résultat attendu : fichier 100% INT.

### 3.2 `coherence_identite.py` (devient le tool générique OBS `project_legal_profiles`)

Étendre la comparaison figé ↔ vivant à ces champs (en plus des 4 déjà en place : `legal_name`, `registered_address`, `legal_form`, `siren`) :

| Attribut `ProjectLegalProfile` | Variable — statuts | Variable — pacte | Comparateur |
|---|---|---|---|
| `capital_social` | `capital_social` (repli `total_capital`) | `capital` | `comparer_nombre(tolerance=Decimal("0.01"))` |
| `objet_social` | `activites_societe` | `activites_societe` | `comparer_texte` |
| `duree_societe` | `duree_societe` | non imprimé | `comparer_nombre` (tolérance stricte) |
| `sigle` | `sigle` | non imprimé | `comparer_texte` |
| `raison_d_etre` | `raison_d_etre` | non imprimé | `comparer_texte` |
| `objectifs_ess` | `objectifs_ess` | non imprimé | `comparer_texte` |
| `lieu_immatriculation` | `rcs` | non imprimé | `comparer_texte` |
| `valeur_nominale` | `valeur_nominale` | `valeur_nominale` | `comparer_nombre(tolerance=Decimal("0.01"))` |
| `nombre_actions` | `nombre_actions` (Article 6, total uniquement — pas les occurrences par associé) | `nombre_actions` (préambule) | `comparer_nombre` (tolérance stricte) |

- Ajouter un paramètre `tolerance: Decimal = Decimal("0")` à `comparer_nombre` (dans `compareurs.py`), appelé avec `Decimal("0.01")` pour `capital_social`/`valeur_nominale` uniquement.
- `duree_societe`/`sigle`/`raison_d_etre`/`objectifs_ess`/`lieu_immatriculation` : statuts uniquement.
- Reclasser `capital_non_renseigne` et son équivalent identité en INT-1 si pas déjà fait.
- Nom de fichier final (garder `coherence_identite.py` ou renommer) : à trancher à l'implémentation, pas bloquant.

### 3.3 `coherence_associes.py`

Ajouter la comparaison figé ↔ vivant pour :

| Type d'associé | Champs à ajouter |
|---|---|
| Personne physique | `date_naissance`, `lieu_naissance`, `nationalite`, `adresse`, `situation_et_regime_matrimonial` |
| Personne morale | `type_societe`, `capital_social`, `siege_social`, `lieu_immatriculation`, `numero_siren`, `representant_prenom`, `representant_nom`, `representant_qualite` |

### 3.4 `coherence_dirigeants.py`

- Ajouter la comparaison figé ↔ vivant pour le président **personne morale** (gap confirmé, patron `premier_president_personne_morale`) : `denomination_sociale`, `forme_juridique`, `capital_social`, `siege_social`, `numero_siren`, `nom_complet_representant`, `adresse_representant` — toutes déjà des colonnes de `company_officers`.
- Président personne physique : aucune extension possible (colonnes absentes de `company_officers`) — hors périmètre.

### 3.5 Nouveau check INT (fichier au choix de l'implémentation, cohérent avec les autres checks arithmétiques)

- Ajouter : identité `nombre_actions × valeur_nominale = capital_social`. Famille INT. Filet de sécurité (déjà bloquant en prevalidation génération) — ne doit normalement jamais se déclencher sur un document récent.

---

## 4. Nouveaux tools à construire

### 4.1 `completude_obligations.py` (famille LEG)

**Prérequis (collecte, hors périmètre de ce fichier)** : table `obligations_documentaire` peuplée, 3 colonnes : `document_type` (`'statuts'` uniquement), `obligation`, `base_legale`.

**Comportement** :
1. Découper les `BlocAudit` du document en lots de ~5 articles.
2. 1 appel LLM par lot : texte des articles du lot + liste complète des obligations pour ce `document_type`. Réponse : pour chaque obligation, `couverte_dans_ce_lot: bool` + `code_section` si vraie.
3. Agrégation : obligation "respectée" si couverte dans au moins un lot.
4. 1 appel LLM final, restreint aux obligations non confirmées après tous les lots : gravité (`bloquant`/`important`/`mineur`) + justification.
5. 1 anomalie LEG par obligation confirmée manquante — `source:'llm'`, jamais `confiance:'haute'`, `cible_type='document'`.

**Exécution** : asynchrone (job + polling). **Cache** : clé `sha256(document_version_id | lot_id ou obligation_id | version_prompt)`, invalide uniquement si `version_prompt` change.

**Portée** : statuts uniquement, jamais le pacte. `code_controle` réservé : `C-01`.

### 4.2 `contradictions_clauses.py` (famille INT, sous-catégorie INT-3)

**3 phases séquentielles, 1 fichier** :

1. **Détection + justification** : 1 seul appel LLM sur le document entier (tous les `BlocAudit`, pas de découpage par lot). Entrée : texte + identifiant stable (`ordre`) de chaque bloc. Sortie : pour chaque contradiction, les identifiants des blocs en conflit (≥2) + `justification`.
2. **Localisation** : code uniquement, jamais le LLM. Résoudre chaque identifiant vers page/`article_reference`/`numero_affiche`/`libelle` via les `BlocAudit` déjà extraits.
3. **Correction** : chercher d'abord dans le cache de règles de doctrine `ReglesConflict` (6-10 règles : `specifique`, `generalite`, `recence`, `complementaire`, `silence`, `redaction_ecrit`). LLM en repli uniquement si aucune règle ne matche, avec `confiance:'faible'`. Jamais appliqué automatiquement — toujours un texte explicatif dans `regle_resolution`.

**Exécution** : asynchrone. **Cache** : par `document_version_id` + `version_prompt`.

**Sortie** : nécessite ≥2 cibles par anomalie → `cible` (bloc principal) + `cibles_additionnelles` (voir 2.2). `code_controle` réservé : `C-11`.

### 4.3 `llm_commun.py` (module partagé entre 4.1 et 4.2 uniquement)

- Schéma de sortie commun : `message_court`, `message`, `gravite`, `confiance`, `incertitude`.
- Garde-fous de prompt communs : ne rien inventer hors du texte fourni ; ne pas signaler si pas sûr ; une liste vide est une réponse valide.
- Aucune logique métier spécifique à LEG ou à INT-3 dans ce module — uniquement le contrat de sortie et les garde-fous de prompt.

### 4.4 Orchestrateur — delta sur `document_audit_agent.py` / `rapport.py`

Ne pas réécrire — modifier :

1. **Sync + async** : `auditer()` reste pour les 7 contrôles synchrones ; si LEG/INT-3 sont dans le périmètre du `document_type`, persister le rapport immédiatement avec `statut='en_cours'`. Un mécanisme séparé (job) exécute LEG/INT-3 en arrière-plan puis **met à jour la même ligne** `document_audits` (jamais une nouvelle) — nouvelles anomalies/entrées de périmètre ajoutées, `statut` recalculé via `finaliser()`.
2. **1-P.2** : avant de lancer un contrôle sur un bloc, vérifier `trouve_dans_pdf` ; si faux, marquer "non exécuté" pour ce bloc. Implémenté une seule fois, au niveau orchestrateur — pas dans chaque tool.
3. **Corriger le bug** : retirer `coherence_dirigeants` de `CONTROLES_PAR_DOCUMENT["pacte_fondateurs"]`.
4. S'assurer que `completude_obligations.py` et `contradictions_clauses.py` respectent le contrat déjà en place : `executer(contexte, anomalies_existantes) -> list[Anomalie]` + attributs `CODE_CONTROLE`/`LIBELLE`/`NOM` + hook optionnel `note_perimetre(contexte) -> str | None`.

---

## 5. Rapport — backend et frontend

### 5.1 Backend

Dépend des migrations de la Section 2. Aucune autre colonne à ajouter (`base_legale`, `correction_proposee`, `reformulation_proposee`, `regle_resolution`, `qui_intervient` existent déjà).

### 5.2 Frontend (écran et export PDF — même structure, pas un format séparé)

1. En-tête : type de document, date, statut global, compteurs par gravité.
2. Périmètre : une ligne par famille (effectué / sans anomalie / avec anomalies / non effectué).
3. 3 sections d'anomalies, une par famille (INT/OBS/LEG), triées par gravité à l'intérieur de chaque section.
4. Par anomalie, 3 zones constantes : **où** (1 ou plusieurs cibles cliquables) / **quoi** (`message`) / **pourquoi-correction** (base légale, justification, ou `regle_resolution`).
5. Le PDF consomme les mêmes champs via un template dédié — aucune donnée supplémentaire à préparer côté orchestrateur pour ce format.

---

## 6. Tests

Non spécifiés dans ce fichier par décision : écrits tool par tool, immédiatement après l'implémentation de chacun, sur la base de son contrat réel (`executer()`, `CODE_CONTROLE`) et des tests existants (`test_contrat.py`, `test_persistance.py`) comme modèle.

---

## 7. Contraintes — ce qu'il ne faut pas construire dans cet incrément

- Pas de génération ou réécriture automatique de contenu.
- Pas d'application automatique d'une correction proposée — toujours un texte pour l'utilisateur, jamais une écriture en base.
- Pas de checklist de conformité du pacte à un modèle type (ex-Bpifrance).
- Pas de verdict global ("document conforme" / "aucun risque") — seulement l'énumération par famille.
- LEG : uniquement la couverture des obligations listées dans `obligations_documentaire` — pas une revue juridique complète au-delà.
- `risques_clauses.py` (détection de clause à risque) : **non inclus dans cet incrément.** Spécifié comme perspective dans `claude/document-audit-agent-specification.md` (Section 7) si repris plus tard — volontairement absent d'ici.

---

## 8. Point non vérifié, à trancher avant implémentation

Le contrôle de complétude structurelle (document vs son propre gabarit `document_templates.obligatoire`, routé en interne/log, jamais dans `document_audit_anomalies` — voir 1-P.4 de la spec) n'a pas été vérifié comme déjà construit dans le code. À vérifier avant de l'ajouter à une liste de tâches — s'il n'existe pas, il manque à ce fichier.
