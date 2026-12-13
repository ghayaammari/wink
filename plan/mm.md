D’accord. On va implémenter **par phases**, avec une validation après chaque phase. Je ne commence aucune modification avant ton feu vert pour la Phase 1.

## Règle de migration

Pendant les premières phases :

- on ne modifie pas l’ancien `pacte_fondateur_copilot_agent.py` ;
- on ne modifie pas les anciens tools Pacte ;
- on ne supprime aucune table `pacte_fondateurs_*` ;
- on utilise `project_copilot_conversations` ;
- on crée d’abord une nouvelle implémentation isolée ;
- on ne bascule le frontend qu’après tests.

# Phase 1 — Structure de conversation et contexte

## Objectif

Préparer la base du Copilot principal pour supporter :

- plusieurs discussions par projet ;
- plusieurs discussions avec le même type de document ;
- plusieurs topics dans une même discussion ;
- le contexte Pacte/Statuts.

## Modifications prévues

Table principale :

```text
project_copilot_conversations
```

Ajouter :

```text
primary_topic
topics JSONB
document_session_id
```

Ajouter dans les messages JSONB un champ :

```json
"context": {
  "topic": "...",
  "domain": "...",
  "document_type": "...",
  "section_code": "...",
  "clause_code": "...",
  "article_reference": "...",
  "selected_text": "..."
}
```

Aucune contrainte unique sur `primary_topic`.

## Tests de fin

- deux discussions Pacte pour le même projet ;
- deux discussions Statuts ;
- plusieurs topics dans une même discussion ;
- conservation des messages JSONB existants.

---

# Phase 2 — Résolution exacte d’une clause

## Objectif

Permettre :

```text
« Explique-moi la clause Cessions libres »
```

sans demander au LLM de deviner le code technique.

## Nouveaux fichiers proposés

```text
agents/contract_agent_v2/tools/resolve_clause_reference.py
agents/contract_agent_v2/services/clause_reference_resolver.py
```

## Fonctionnement

1. vérifier le `clause_code` du contexte ;
2. chercher un code exact ;
3. chercher un titre exact ;
4. chercher un alias ;
5. chercher une correspondance textuelle ;
6. retourner plusieurs candidats si nécessaire ;
7. demander une confirmation si ambiguïté.

## Tests de fin

- code exact ;
- titre exact ;
- fautes Courantes ;
- homonymes ;
- clause inexistante ;
- Pacte ;
- Statuts.

---

# Phase 3 — Contenu et explication d’une clause

## Objectif

Répondre à :

```text
« Explique-moi cette clause »
```

à partir du texte réellement stocké en base.

## Nouveaux outils

```text
agents/contract_agent_v2/tools/get_clause_content.py
agents/contract_agent_v2/tools/explain_clause.py
```

## Fonctionnement

```text
resolve_clause_reference
        ↓
get_clause_content
        ↓
explain_clause
        ↓
réponse + sources
```

## Base utilisée

```text
contract_clause_library
clause_validity_criteria
content_embeddings
legal_texts
```

## Tests de fin

- le texte renvoyé vient bien de la BD ;
- les variables sont transmises ;
- les sources sont présentes ;
- aucune clause inexistante n’est inventée ;
- Pacte et Statuts fonctionnent.

---

# Phase 4 — Article et clauses liées

## Objectif

Permettre :

```text
« Explique l’article 1843-4 et ses clauses »
```

## Nouveaux services

```text
agents/contract_agent_v2/tools/resolve_article_reference.py
agents/contract_agent_v2/tools/list_article_clauses.py
agents/contract_agent_v2/tools/explain_article.py
```

## Relation de données

Il faudra vérifier puis éventuellement créer une relation explicite :

```text
contract_clause_article_links
```

Avec :

```text
document_type
clause_library_id
legal_text_id
relation_type
```

## Flux

```text
resolve_article_reference
        ↓
list_article_clauses
        ↓
explain_clause pour chaque clause
        ↓
synthèse
```

## Tests de fin

- article exact ;
- article ambigu ;
- article sans clause liée ;
- article avec plusieurs clauses ;
- sources correctement rattachées.

---

# Phase 5 — ContractCopilotAgent

## Objectif

Créer un agent unique pour :

```text
pacte_fondateurs
statuts
```

## Nouveau fichier

```text
agents/contract_agent_v2/contract_copilot_agent.py
```

## Responsabilités

- recevoir l’historique ;
- recevoir le contexte du message ;
- choisir les bons tools ;
- exécuter la boucle Groq ;
- synthétiser la réponse ;
- retourner les sources ;
- ne jamais inventer un code de clause ou une référence légale.

On ne créera pas :

```text
PacteAgent
StatutsAgent
ArticleAgent
ValidationAgent
```

Les différences entre Pacte et Statuts seront gérées par le `document_type` et les données.

---

# Phase 6 — Intégrer le nouvel agent à l’orchestrateur général

## Fichiers à adapter

```text
agents/orchestrator/copilot_agent_service.py
backend/entrepreneur/services/copilot_service.py
```

## Modification

Ajouter le domaine :

```python
"contract"
```

Le routage devient :

```text
reglementaire
conformite
matching
matching_investisseur
contract
```

## Règle de routage

- si le message a un contexte `pacte_fondateurs` ou `statuts`, route vers `contract` ;
- sinon, le routeur LLM choisit le domaine ;
- un message peut avoir un topic différent dans la même conversation.

Exemple :

```text
message 1 → contract
message 2 → conformite
message 3 → matching
```

Tout cela reste dans la même `conversation_id`.

---

# Phase 7 — API et frontend unifiés

## Frontend

Créer un composant général utilisable dans :

```text
CopilotPage
PacteFondateursV2Page
StatutsSasPage
```

La bulle Pacte/Statuts transmet :

```text
topic
document_type
document_session_id
section_code
clause_code
```

## Sidebar

La sidebar affiche la liste des conversations :

```text
Pacte — Cessions libres
Pacte — Article 1843-4
Statuts — Direction
Question RGPD
```

Elle charge les messages uniquement quand une conversation est sélectionnée.

## Ancienne page Pacte

Le widget ancien reste disponible pendant la phase de test.

On ne le supprime pas avant la validation complète de la nouvelle version.

---

# Phase 8 — Tests d’intégration

Tester :

- une question sur une clause ;
- une question sur un article ;
- plusieurs topics dans une même discussion ;
- plusieurs discussions avec le même topic ;
- l’ouverture d’une nouvelle bulle ;
- la persistance de l’historique ;
- les sources ;
- les cas ambigus ;
- les erreurs Groq ;
- l’absence de document dans la base.

---

# Phase 9 — Bascule et nettoyage

Après validation :

1. basculer le frontend vers le nouveau ContractCopilotAgent ;
2. garder l’ancien système comme secours ;
3. vérifier les conversations et les réponses ;
4. migrer éventuellement l’historique ;
5. supprimer l’ancien agent Pacte ;
6. supprimer ses tools ;
7. supprimer les anciennes tables Pacte ;
8. faire ce nettoyage dans une PR séparée.

# Phase 10 — Validation finale du document

 seulement après les phases d’explication :

```text
validate_document
```

Cette phase vérifiera :

- les clauses présentes ;
- les champs obligatoires ;
- les critères de validité ;
- les articles liés ;
- la cohérence avec le profil ;
- les valeurs du document ;
- les incohérences de rédaction ;
- les problèmes de forme ;
- un rapport structuré.

## Ordre recommandé

```text
Phase 1 : conversations et contexte
Phase 2 : résolution des clauses
Phase 3 : explication d’une clause
Phase 4 : explication d’un article
Phase 5 : ContractCopilotAgent
Phase 6 : orchestrateur
Phase 7 : frontend
Phase 8 : tests
Phase 9 : bascule et nettoyage
Phase 10 : validation finale
```

Le premier livrable sera uniquement :

```text
question sur une clause
→ résolution exacte
→ texte réel de la base
→ explication Groq
→ réponse avec sources
```

Je n’ai rien modifié. Quand tu valides cette organisation, on commence la **Phase 1**.