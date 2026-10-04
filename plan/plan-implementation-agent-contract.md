# Plan d’implémentation — Contract Agent

## 1. Ne pas toucher à l’ancien Pacte

Pendant cette phase, on ne modifie pas :

```text
agents/agent_pacte_fondateur/**
backend/entrepreneur/routes/pacte_fondateur_copilot_router.py
```

On ne modifie pas non plus les tables :

```text
pacte_fondateurs_conversations
pacte_fondateurs_messages
pacte_fondateurs_responses
pacte_fondateurs_response_sources
```

Elles restent disponibles comme solution de secours.

# 2. Nouveau chemin à créer

Je propose de créer temporairement un espace isolé :

```text
agents/contract_agent_v2/
```

Structure :

```text
agents/contract_agent_v2/
├── __init__.py
├── contract_copilot_agent.py
├── tools/
│   ├── resolve_clause_reference.py
│   ├── get_clause_content.py
│   ├── explain_clause.py
│   ├── resolve_article_reference.py
│   ├── list_article_clauses.py
│   └── explain_article.py
└── services/
    ├── contract_knowledge_service.py
    ├── clause_reference_resolver.py
    └── article_clause_link_service.py
```

Plus tard, lorsque la version sera validée, cet ensemble pourra être renommé en :

```text
agents/contract_agent/
```

# 3. Agent unique proposé

Créer :

```text
ContractCopilotAgent
```

dans :

```text
agents/contract_agent_v2/contract_copilot_agent.py
```

Il gère les deux types de documents :

```text
pacte_fondateurs
statuts
```

Il ne faut pas créer :

```text
PacteAgent
StatutsAgent
ArticleAgent
ValidationAgent
```

L’orchestrateur général appellera toujours le même agent `ContractCopilotAgent`.

# 4. Outils de résolution

## `resolve_clause_reference`

But :

```text
« Explique-moi la clause Cessions libres »
```

vers :

```text
cessions_libres
```

Entrées :

```json
{
  "document_type": "pacte_fondateurs",
  "query": "Cessions libres",
  "current_clause_code": null
}
```

Sortie :

```json
{
  "status": "exact",
  "matches": [
    {
      "code_clause": "cessions_libres",
      "titre_clause": "Cessions libres",
      "document_type": "pacte_fondateurs"
    }
  ]
}
```

La résolution doit suivre cet ordre :

1. `clause_code` fourni par la page ;
2. code exact écrit dans le message ;
3. titre exact ;
4. alias ;
5. recherche textuelle ;
6. recherche sémantique.

Si plusieurs résultats sont possibles, l’agent doit demander une confirmation.

Il ne doit jamais choisir silencieusement un code inventé.

## `get_clause_content`

Récupère le contenu réel en base :

```text
contract_clause_library
```

Sortie :

```json
{
  "document_type": "pacte_fondateurs",
  "code_clause": "cessions_libres",
  "titre_clause": "Cessions libres",
  "description_clause": "...",
  "texte_clause": "...",
  "variables_requises": [],
  "criteres_validite": [],
  "sources": []
}
```

Cette tool est déterministe. Elle ne rédige pas l’explication.

## `explain_clause`

Prend le texte récupéré en base et le transmet au LLM pour produire une explication claire.

Entrée :

```json
{
  "document_type": "pacte_fondateurs",
  "code_clause": "cessions_libres",
  "valeurs": {}
}
```

La réponse doit contenir :

- le rôle de la clause ;
- ce qu’elle protège ;
- les éléments importants ;
- l’impact des valeurs saisies ;
- les sources utilisées.

# 5. Outils pour les articles

## `resolve_article_reference`

Résout :

```text
« article 1843-4 du Code civil »
```

en utilisant la table :

```text
legal_texts
```

Sortie :

```json
{
  "legal_text_id": "...",
  "code_source": "Code civil",
  "article_numero": "1843-4",
  "texte_article": "...",
  "sources": []
}
```

## `list_article_clauses`

Retourne les clauses liées à l’article.

Mais il faudra probablement créer une relation explicite, par exemple :

```text
contract_clause_article_links
```

avec :

```text
document_type
clause_library_id
legal_text_id
relation_type
```

Cette relation est importante : on ne doit pas inventer les clauses d’un article à partir d’une simple similarité.

## `explain_article`

Flux recommandé :

```text
resolve_article_reference
        ↓
list_article_clauses
        ↓
explain_clause pour chaque clause pertinente
        ↓
synthèse du ContractCopilotAgent
```

Il vaut mieux que `explain_article` soit une action composée de l’agent plutôt qu’une tool qui appelle récursivement d’autres tools LLM.

# 6. Premier flux utilisateur

## Question sur une clause

```text
« Explique-moi la clause Cessions libres »
```

```text
GeneralCopilot
      ↓
Orchestrateur
      ↓
ContractCopilotAgent
      ↓
resolve_clause_reference
      ↓
get_clause_content
      ↓
explain_clause
      ↓
Réponse + sources
```

## Question sur un article

```text
« Explique l’article 1843-4 et les clauses liées »
```

```text
resolve_article_reference
      ↓
list_article_clauses
      ↓
explain_clause
      ↓
synthèse
```

# 7. Utiliser la base du Copilot principal

La nouvelle conversation doit utiliser :

```text
project_copilot_conversations
```

Le champ existant :

```text
messages JSONB
```

reste utilisé.

Il faudra ajouter à la table principale :

```text
primary_topic
topics JSONB
document_session_id
```

Exemple :

```json
{
  "primary_topic": "pacte_fondateurs",
  "topics": [
    "pacte_fondateurs",
    "rgpd",
    "matching"
  ],
  "document_session_id": "..."
}
```

Il n’y aura pas de contrainte unique sur `primary_topic`.

Plusieurs conversations peuvent donc avoir :

```text
primary_topic = pacte_fondateurs
```

# 8. Plusieurs topics dans une même discussion

Une discussion reste une ligne unique :

```text
conversation_id = 123
```

Mais chaque message possède son propre contexte :

```json
{
  "role": "user",
  "content": "Explique cette clause",
  "context": {
    "topic": "pacte_fondateurs",
    "domain": "contract",
    "document_type": "pacte_fondateurs",
    "clause_code": "cessions_libres"
  }
}
```

Puis :

```json
{
  "role": "user",
  "content": "Suis-je conforme au RGPD ?",
  "context": {
    "topic": "rgpd",
    "domain": "conformite"
  }
}
```

Les deux messages restent dans :

```text
conversation_id = 123
```

Mais l’orchestrateur les envoie vers des agents différents.

Donc :

```text
nouvelle discussion ≠ nouveau topic
```

- nouvelle discussion : l’utilisateur clique sur « Nouvelle discussion » ou ouvre une nouvelle bulle ;
- nouveau topic : nouveau message dans la même discussion ;
- l’orchestrateur choisit l’agent selon le topic du message.

# 9. API de conversation

La création d’une conversation doit accepter :

```http
POST /projects/{project_id}/copilot/conversations
```

```json
{
  "topic": "pacte_fondateurs",
  "document_session_id": "..."
}
```

Pour une discussion générale :

```json
{
  "topic": "general"
}
```

Le message doit accepter un contexte :

```json
{
  "content": "Explique cette clause",
  "topic": "pacte_fondateurs",
  "domain": "contract",
  "document_type": "pacte_fondateurs",
  "document_session_id": "...",
  "section_code": "...",
  "clause_code": "...",
  "selected_text": "..."
}
```

# 10. Intégration de l’orchestrateur

Modifier progressivement :

```text
agents/orchestrator/copilot_agent_service.py
```

Ajouter :

```python
"contract"
```

au type de domaine.

Ajouter ensuite dans :

```text
backend/entrepreneur/services/copilot_service.py
```

le chargement :

- du `topic` ;
- du `document_session_id` ;
- du `section_code` ;
- du `clause_code` ;
- du `selected_text`.

Pour un message avec :

```text
topic = pacte_fondateurs
topic = statuts
```

on construit le jeu de tools `contract`.

Pour un message sans contexte contractuel, l’orchestrateur utilise le routeur actuel.

# 11. Réutilisation des services existants

Les nouveaux tools ne doivent pas réinventer la lecture des données.

À réutiliser :

```text
backend/shared/knowledge_base/services/contract_clause_library_service.py
backend/shared/knowledge_base/services/clause_validity_criteria_service.py
backend/shared/knowledge_base/services/content_embeddings_service.py
backend/shared/knowledge_base/models/legal_texts.py
agents/contract_agent/clause_explanation_service.py
agents/contract_agent/article_explanation_service.py
```

On peut créer des wrappers dans `contract_agent_v2` pour ne pas modifier les services existants.

# 12. Plan d’implémentation

## Phase 1 — Schéma de conversation

Créer une migration pour ajouter à `project_copilot_conversations` :

```text
primary_topic
topics
document_session_id
```

Ajouter le champ `context` dans les messages JSONB.

Critère de fin :

- plusieurs conversations avec le même `project_id` ;
- plusieurs conversations avec le même `topic` ;
- plusieurs topics dans une même conversation.

## Phase 2 — Résolution des clauses

Créer :

```text
resolve_clause_reference.py
get_clause_content.py
```

Ajouter des tests pour :

- code exact ;
- titre exact ;
- alias ;
- homonymes ;
- clause absente ;
- document Pacte ;
- document Statuts.

## Phase 3 — Résolution des articles

Créer :

```text
resolve_article_reference.py
list_article_clauses.py
```

Si les relations article ↔ clause n’existent pas déjà, créer une table de liaison dédiée.

## Phase 4 — ContractCopilotAgent

Créer :

```text
agents/contract_agent_v2/contract_copilot_agent.py
```

L’agent doit :

- accepter un historique ;
- recevoir le contexte du message ;
- choisir le bon tool ;
- appeler les tools ;
- synthétiser la réponse ;
- retourner les sources.

## Phase 5 — Intégration au Copilot principal

Ajouter :

- le domaine `contract` ;
- les tools contractuels ;
- la persistance dans `project_copilot_conversations` ;
- le contexte par message.

## Phase 6 — Frontend

Créer un composant général utilisable dans :

```text
CopilotPage
PacteFondateursV2Page
StatutsSasPage
```

Le composant reçoit :

```text
topic
document_type
document_session_id
section_code
clause_code
```

La sidebar charge seulement la liste des conversations.

La bulle Pacte/Statuts peut créer une nouvelle discussion.

## Phase 7 — Validation du résultat

Tester :

- une question sur une clause ;
- une question sur un article ;
- plusieurs topics dans une même conversation ;
- plusieurs conversations du même topic ;
- l’ouverture d’une nouvelle bulle ;
- la persistance de l’historique ;
- les sources ;
- l’ambiguïté des noms de clauses.

## Phase 8 — Validation finale du document

Seulement après stabilisation de l’explication :

- charger le document ;
- récupérer les critères ;
- comparer avec le profil ;
- détecter les incohérences ;
- générer un rapport ;
- permettre au Copilot de l’expliquer.

# 13. Ce qu’il ne faut pas faire

- ne pas supprimer l’ancien Copilot Pacte maintenant ;
- ne pas créer une nouvelle table de messages ;
- ne pas créer un agent par document ;
- ne pas faire deviner les codes de clause au LLM ;
- ne pas mélanger articles et clauses sans relation de base ;
- ne pas créer une conversation par topic ;
- ne pas faire afficher tous les messages de toutes les discussions en même temps.

## Ordre recommandé

```text
1. Schéma conversation principal
2. resolve_clause_reference
3. get_clause_content
4. explain_clause
5. resolve_article_reference
6. list_article_clauses
7. ContractCopilotAgent
8. Orchestrateur
9. Frontend
10. Tests
11. Validation finale
```

Le premier livrable raisonnable est donc :

```text
question sur une clause
→ résolution exacte
→ texte réel de la BD
→ explication Groq
→ réponse avec sources
```

Une fois cet MVP stable, on ajoutera l’explication d’un article puis la validation finale.
