# ContractAgent, routage du Copilot et Floating Copilot

> **État :** implémenté sur les phases 1 à 7.3, non commité.
> **Périmètre :** explication des clauses et articles du Pacte de fondateurs et des Statuts pendant leur rédaction, conversation persistante, routage par domaine et assistant flottant global.

Ce document décrit l'implémentation réellement présente dans le dépôt. Il complète les plans de phases 1 à 7 et doit être mis à jour à chaque évolution du routage, des tools ou de l'interface flottante.

---

## 1. Objectif

Le système doit permettre à un entrepreneur de poser une question libre pendant la rédaction de son document :

- « Explique cette clause » ;
- « Que dit l'article 5 ? » ;
- « Quelles clauses concernent le transfert du siège ? ».

La réponse doit être construite à partir des données réellement présentes dans la base, sans inventer :

- de code de clause ;
- de code technique ;
- de clause inexistante ;
- de document ;
- de source.

Le même Copilot reste disponible pour les questions générales :

- RGPD ;
- AI Act ;
- secteurs réglementés ;
- création d'entreprise ;
- matching.

---

## 2. Architecture générale

```text
Frontend
   │
   │  POST message
   │  { content, context, tronquer_a }
   ▼
copilot_service
   │  Charge le projet, l'historique et les outils
   ▼
orchestrateur
   │  Analyse le message et le contexte
   ├── reglementaire       → administrative_agent
   ├── conformite          → compliance_agent
   ├── matching            → matching_copilot
   ├── matching_investisseur → matching_investisseur_copilot
   └── contract             → ContractAgent
                              │
                              ├── boucle interne de collecte
                              ├── rendu texte déterministe
                              └── rédaction finale par LLM
   │
   ▼
copilot_service
   │  Persiste le message utilisateur, la réponse, le contexte et les sources
   ▼
project_copilot_conversations
   │
   ▼
CopilotContext / Floating_copilot / CopilotPage
```

Le routage reste dans :

```text
agents/orchestrator/copilot_agent_service.py
```

Le `ContractAgent` ne remplace pas l'orchestrateur : il est l'agent spécialisé du domaine `contract`.

---

## 3. Requêtes API

### 3.1 Création d'une conversation

Route :

```http
POST /projects/{project_id}/copilot/conversations
```

Corps actuel :

```json
{}
```

La création est volontairement neutre. Une conversation peut ensuite discuter de plusieurs sujets :

```text
Pacte → RGPD → Matching → Statuts
```

`primary_topic` et `topics` restent des colonnes de compatibilité et d'affichage, mais ne sont plus utilisés pour choisir un agent. Les topics sont mis à jour à partir des contextes des messages.

### 3.2 Envoi d'un message

Route :

```http
POST /projects/{project_id}/copilot/conversations/{conversation_id}/message
```

Corps :

```json
{
  "content": "Explique cette clause",
  "context": {
    "topic": "pacte_fondateurs",
    "domain": "contract",
    "document_type": "pacte_fondateurs",
    "document_session_id": "uuid-session",
    "section_code": "section-1",
    "clause_code": "clause-1",
    "article_reference": null,
    "selected_text": null
  },
  "tronquer_a": null
}
```

`content` est toujours la source principale du routage. `context` accompagne le message et sert d'indice à l'orchestrateur et au ContractAgent.

`tronquer_a` est utilisé uniquement pour l'édition d'un ancien message : les messages à partir de cet index sont supprimés avant le nouvel envoi.

### 3.3 Réponse

```json
{
  "conversation_id": "uuid",
  "reponse": "...",
  "rediriger_vers": null,
  "ancrage_verifie": null,
  "sources": [
    {
      "source_type": "contract_clauses_library",
      "source_id": "uuid",
      "citation": "Clause « Siège social »"
    }
  ]
}
```

Les sources sont ajoutées par le backend à partir des tools. Le LLM final ne les invente pas et ne les reçoit pas dans son payload de rédaction.

---

## 4. Routage par domaine

### 4.1 Domaines

L'orchestrateur reconnaît cinq domaines :

| Domaine | Délégation |
|---|---|
| `reglementaire` | `administrative_agent` |
| `conformite` | `compliance_agent` |
| `matching` | `matching_copilot` |
| `matching_investisseur` | `matching_investisseur_copilot` |
| `contract` | `ContractAgent` |

### 4.2 Priorité du message

Le routage applique ces règles :

1. le contenu du message est analysé en premier ;
2. le contexte de page aide seulement à interpréter les références relatives ;
3. le contexte ne force jamais un domaine ;
4. une question sans rapport avec le document est envoyée vers l'agent général approprié.

Exemples :

| Page | Message | Résultat |
|---|---|---|
| Pacte | « Explique cette clause » | `contract` + Pacte |
| Pacte | « Dois-je faire un RGPD ? » | `conformite` |
| Statuts | « Explique cet article » | `contract` + Statuts |
| Page générale | « Explique cette clause » | `contract`, puis clarification Pacte/Statuts |
| Page générale | « Explique l'article 5 des statuts » | `contract` + Statuts |

### 4.3 Conflit de document

Le `document_type` de la page est la source de vérité.

Si la page est `statuts` et que le message mentionne explicitement le Pacte :

```text
Context : statuts
Message : « Explique l'article 5 du Pacte »
```

Le système :

1. détecte le conflit ;
2. collecte les articles du document actif (`statuts`) ;
3. ne remplace jamais `document_type` ;
4. demande au LLM final de répondre directement sur les Statuts ;
5. ne montre pas au utilisateur le fonctionnement interne du routage.

---

## 5. ContractAgent : deux phases

Fichier principal :

```text
agents/contract_agent_v2/agent_contract.py
```

Le ContractAgent sépare la collecte des faits et la rédaction.

```text
Question
   │
   ▼
Phase 1 : boucle LLM + tools
   │
   ├── tools déterministes
   ├── collecte des textes, candidats et articles
   └── sortie de collection ignorée par l'utilisateur
   │
   ▼
Rendu texte déterministe
   │
   ▼
Phase 2 : LLM final sans tools
   │
   ├── question
   ├── document actif
   ├── titres lisibles
   ├── textes disponibles
   └── consignes de rédaction
   │
   ▼
Réponse utilisateur
```

### 5.1 Phase 1 — collecte

La première boucle utilise les tools du ContractAgent. Sa sortie structurée est interne et n'est pas renvoyée telle quelle au frontend.

Objectifs :

- résoudre une clause ou un article ;
- lire le texte réel de la clause ;
- récupérer les valeurs et critères disponibles ;
- expliquer un article si nécessaire ;
- trouver les candidats lorsque la demande est ambiguë ;
- trouver les articles disponibles lorsqu'un article est absent.

### 5.2 Rendu des faits

Les résultats bruts ne sont pas envoyés tels quels au LLM final.

Un renderer déterministe les transforme en texte lisible :

```text
Question utilisateur :
Transfert du siège social

Document actif :
Statuts

Données disponibles :

Plusieurs clauses correspondent à la demande.

- Siège social
- Transfert du siège par décision des associés
- Transfert du siège avec ratification
```

Le renderer ne transmet pas :

- les noms de tools ;
- les étapes de la boucle ;
- les `code_clause` ;
- les `code_section` ;
- les `clause_library_id` ;
- les noms techniques des variables ;
- les citations sources.

### 5.3 Phase 2 — rédaction finale

Le LLM final :

- ne reçoit aucun tool ;
- reçoit la question et les faits sous forme de texte ;
- répond directement à l'utilisateur ;
- ne change pas le document actif ;
- ne demande pas à l'utilisateur de comprendre le routage ;
- ne reformule pas les codes techniques ;
- présente les clauses ou articles par leurs titres lisibles.

La configuration dédiée est :

```text
agents/config/llm_config.yaml
contract_agent_v2.final
```

Le prompt dédié est :

```text
agents/config/prompts.yaml
contract_agent_v2.final_system
```

### 5.4 Nettoyage de sortie

Une barrière déterministe supprime encore les codes techniques connus du tour avant persistance :

```text
code_clause
code_section
clause_library_id
```

Cette barrière est une protection supplémentaire. La règle principale reste : le LLM final ne reçoit pas ces valeurs dans son payload.

### 5.5 Sources

Les sources sont collectées par les tools et conservées dans :

```python
ContractAgentResult.sources
```

Elles sont ajoutées à la réponse après la rédaction finale. Le LLM n'est pas chargé de produire les citations.

---

## 6. Tools du ContractAgent

### 6.1 `resolve_clause_reference`

Rôle : résoudre une clause par code, titre, contexte ou similarité textuelle.

Entrées principales :

```text
document_type
query
current_clause_code
selected_text
```

Sorties :

- `exact` : une clause a été identifiée ;
- `ambiguous` : plusieurs candidats ;
- `not_found` : aucune clause trouvée ;
- `needs_clarification` : demande insuffisante.

Source : `contract_clause_library`.

### 6.2 `get_clause_content`

Rôle : lire le texte réel d'une clause déjà résolue.

Entrées :

```text
document_type
code_clause
```

Retourne notamment :

- le titre lisible ;
- le texte de la clause ;
- les variables métier ;
- les critères de validité.

### 6.3 `explain_clause`

Rôle : produire une explication pédagogique à partir du texte réel.

Flux :

```text
get_clause_content
→ clause_explanation_service
→ explication Groq
→ sources
```

Le résultat est un fait pour la phase de rédaction finale, pas une réponse directement exposée.

### 6.4 `resolve_article_reference`

Rôle : résoudre un article du document actif par référence ou titre.

Sorties :

- `exact` ;
- `ambiguous` ;
- `not_found` ;
- `needs_clarification`.

Si l'article est absent, les articles disponibles sont ajoutés au résultat pour que le LLM final puisse proposer un choix.

### 6.5 `list_document_articles`

Rôle : lister les articles disponibles dans `document_templates` pour le document actif.

Les groupes d'articles sont construits par :

```text
document_article_service.grouper_articles()
```

Cette tool ne consulte jamais une session de génération.

### 6.6 `list_article_clauses`

Rôle : lister les clauses rattachées à un article.

Entrées :

```text
document_type
article_reference
```

Elle utilise les relations réelles entre `document_templates` et les clauses.

### 6.7 `explain_article`

Rôle : expliquer un article et ses clauses.

Flux :

```text
list_article_clauses
→ get_clause_content pour chaque clause
→ explain_clause pour les explications
→ explain_document_article
→ sources
```

Cette tool peut déclencher plusieurs appels LLM internes pour un article contenant plusieurs clauses.

---

## 7. Sources de données

### 7.1 `document_templates`

Utilisé pour :

- la structure des articles ;
- les titres de headers ;
- les `code_section` ;
- les `article_reference` ;
- les articles disponibles.

La migration :

```text
f6b7c8d9e0f1_add_article_reference_document_templates.py
```

ajoute :

```text
document_templates.article_reference
```

et l'index :

```text
(document_type, article_reference)
```

### 7.2 `contract_clause_library`

Utilisé pour :

- les codes techniques internes ;
- les titres de clauses ;
- les textes ;
- les variables ;
- les critères de validité.

Les codes restent internes à la boucle de collecte.

### 7.3 Backfills

Scripts ciblés :

```text
backend/entrepreneur/scripts/backfill_pacte_fondateurs_article_references.py
backend/entrepreneur/scripts/backfill_statuts_article_references.py
```

Ils lisent les squelettes JSON et ne modifient que les lignes `document_templates` existantes. Les seeds ne sont pas modifiés.

---

## 8. État frontend partagé

### 8.1 `CopilotContext`

Fichier :

```text
frontend/src/entrepreneur/context/CopilotContext.tsx
```

Il centralise :

- `projectId` ;
- la liste des conversations ;
- la conversation active ;
- les messages ;
- `isSending` ;
- `sendError` ;
- `pageContext` ;
- `sendMessage()` ;
- la création et la sélection de conversation.

`CopilotPage` ne reçoit plus l'état via son propre appel direct à l'API : il consomme `useCopilot()`.

### 8.2 `sendMessage()`

La méthode centrale :

1. ajoute le message utilisateur de manière optimiste ;
2. choisit le contexte de page si aucun contexte explicite n'est fourni ;
3. envoie la requête ;
4. ajoute la réponse ;
5. ajoute les sources ;
6. rafraîchit les conversations ;
7. gère l'erreur et les doubles envois.

L'édition utilise toujours `baseMessages` et `tronquerA` pour conserver le comportement de troncature.

### 8.3 `pageContext`

Les pages publient leur contexte avec :

```typescript
useCopilotPageContext(...)
```

Les contextes Pacte et Statuts sont déjà publiés. Les autres pages disposent d'un contexte vide ou devront publier leur domaine lors d'une phase ultérieure.

---

## 9. Floating Copilot

### 9.1 Composant

Fichier :

```text
frontend/src/entrepreneur/components/copilot/Floating_copilot.tsx
```

Nom du composant :

```text
Floating_copilot
```

### 9.2 Montage global

Le composant est monté dans :

```text
frontend/src/shared/components/DashboardLayout.tsx
```

Il est global pour l'espace entrepreneur et n'est pas monté page par page.

### 9.3 Pages où il est masqué

Le composant est masqué sur :

```text
/entrepreneur/copilot
/entrepreneur/profile
/entrepreneur/mon-projet/informations-generales
/entrepreneur/mon-projet/informations-legales
/entrepreneur/mon-projet/equipe-capital
/entrepreneur/mon-projet/dirigeants
/entrepreneur/mon-projet/vitrine-publique
```

Il reste visible sur Pacte et Statuts.

### 9.4 Affichage

Le Floating Copilot affiche :

- le titre de la conversation ;
- le document ou le topic courant ;
- les messages partagés ;
- les sources reçues ;
- l'état d'envoi ;
- les erreurs ;
- le champ de question.

Il utilise `sendMessage()` et ne possède pas son propre historique.

### 9.5 Ancien widget Pacte

Fichiers conservés :

```text
frontend/src/entrepreneur/pacteFondateurCopilot/PacteFondateurCopilotWidget.tsx
frontend/src/entrepreneur/pacteFondateurCopilot/pacteFondateurCopilotApi.ts
```

Le widget n'est plus monté sur `PacteFondateursV2Page`. Il reste disponible comme solution de secours et ne doit pas être supprimé avant la phase de nettoyage.

---

## 10. Tests et état de validation

Tests automatisés actuels :

```text
19 tests OK
```

Couverture :

- routage par message et contexte ;
- non-forçage du domaine contractuel ;
- conflits de document ;
- résolution de clause ;
- résolution d'article ;
- absence de code technique dans la réponse ;
- payload final textuel sans JSON ;
- appels de tools d'articles.

Frontend :

```text
npm run lint : 0 erreur
```

Le build TypeScript conserve des erreurs préexistantes dans :

```text
src/chercheur/pages/ResearcherProfileDetailsPage.tsx
src/entrepreneur/pages/ProjectPublicProfilePage.tsx
```

Ces erreurs ne concernent pas le ContractAgent.

---

## 11. Limites connues

- Les contextes de page sont publiés pour Pacte et Statuts ; les autres domaines devront être ajoutés progressivement.
- La sélection de texte dans le PDF n'est pas encore reliée à `selected_text`.
- La page Copilot complète n'affiche pas encore les sources de la même manière que le Floating Copilot.
- La sidebar n'affiche pas encore les topics sous forme de labels distincts.
- Le Floating Copilot ne fait pas encore d'auto-scroll automatique lors d'une réponse longue.
- Le test navigateur avec une vraie conversation Groq reste à faire.
- L'ancien widget Pacte et ses endpoints restent présents jusqu'à une phase de nettoyage séparée.
- Les changements ne sont pas commités.

---

## 12. Fichiers principaux

### Backend et agents

```text
agents/contract_agent_v2/agent_contract.py
agents/contract_agent_v2/services/clause_reference_resolver.py
agents/contract_agent_v2/services/article_reference_resolver.py
agents/contract_agent_v2/services/document_article_service.py
agents/contract_agent_v2/tools/resolve_clause_reference.py
agents/contract_agent_v2/tools/get_clause_content.py
agents/contract_agent_v2/tools/explain_clause.py
agents/contract_agent_v2/tools/resolve_article_reference.py
agents/contract_agent_v2/tools/list_article_clauses.py
agents/contract_agent_v2/tools/list_document_articles.py
agents/contract_agent_v2/tools/explain_article.py
agents/orchestrator/copilot_agent_service.py
agents/config/llm_config.yaml
agents/config/prompts.yaml
backend/entrepreneur/services/copilot_service.py
backend/entrepreneur/schemas/copilot_schemas.py
backend/entrepreneur/routes/copilot_router.py
```

### Frontend

```text
frontend/src/entrepreneur/context/CopilotContext.tsx
frontend/src/entrepreneur/pages/CopilotPage.tsx
frontend/src/entrepreneur/pages/PacteFondateursV2Page.tsx
frontend/src/entrepreneur/pages/StatutsSasPage.tsx
frontend/src/entrepreneur/components/copilot/Floating_copilot.tsx
frontend/src/entrepreneur/components/copilot/CopilotSidebarConversations.tsx
frontend/src/shared/components/DashboardLayout.tsx
frontend/src/entrepreneur/api/copilotApi.ts
```

---

## 13. Principe de maintenance

Toute évolution doit respecter les règles suivantes :

1. les tools déterministes restent la source des faits ;
2. le LLM final ne reçoit pas les résultats JSON bruts ;
3. le payload final est rendu en texte lisible ;
4. le LLM final ne voit ni les tools ni les étapes internes ;
5. le `document_type` du contexte n'est jamais remplacé automatiquement ;
6. les codes techniques ne sont jamais affichés ;
7. les sources sont ajoutées par le backend, jamais inventées par le LLM ;
8. l'ancien système Pacte reste conservé jusqu'à une phase de nettoyage validée.
