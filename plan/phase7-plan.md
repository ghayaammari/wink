## Ce que j’ai demander : 
0- je veut pas le contractCopilot flottant seulement limiter pour les questions de contrat comme pour le copilot de pacte de fondateur 
1- alors pour pact fondateur copilot je veut keep son code mais je veut qu'il soit invisible sur la page pacte fondateur 
2- pour le copilot flottent je veut l'appeler Floating_copilot je veut qu'il soit afficher dans tous les pages sauf que lorsque en ouvre copilot apartir de la sidebar , ou il ouvre les pages de gerer profile  
3- et pour chaque page ou il est en envoi un contexte different comme pour les pages pact fondateur et status , mais l'orchestrateur doit tjr verifier que le msg dans sont question est liee a la page where he is opened , donc il doit verifier le context avec le msg parceque user peut pauser question liee a une information qui n'est pas liee a la page courante .. pour acheminer vers la correct page et tjr en favorise le continue du msg ...
4 - alors c'est ca ce que je veut pour le copilot flottont 

donc ce que je demande de vous : 
comprendre ce que je veut implementer et me dire qu'est ce que vous avez compris et vous me donner le plan d'implementation 

## Ce que j’ai compris

### 1. Un seul Floating Copilot global

Je ne veux pas un widget réservé uniquement au Pacte/Statuts.

Le nouveau composant s’appellera :

```text
Floating_copilot
```

Il sera affiché dans tout l’espace entrepreneur, sur les pages}Pacte, Statuts, conformité, plan d’action, recherche, investissement, etc.

Il sera masqué :

- sur `/entrepreneur/copilot`, car la page Copilot complète sera déjà ouverte ;
- sur les pages de gestion du profil ;
- mais pas sur tout `/entrepreneur/mon-projet`, car le Pacte et les Statuts doivent continuer à l’afficher.

Le composant sera monté dans `DashboardLayout`, pas dans chaque page.

---

### 2. L’ancien Copilot Pacte reste mais devient invisible

Le code existant sera conservé :

```text
frontend/src/entrepreneur/pacteFondateurCopilot/PacteFondateurCopilotWidget.tsx
frontend/src/entrepreneur/pacteFondateurCopilot/pacteFondateurCopilotApi.ts
```

On retirera seulement son affichage dans :

```text
PacteFondateursV2Page.tsx
```

Le nouveau `Floating_copilot` remplacera visuellement l’ancien widget sur la page Pacte.

Aucun ancien endpoint, agent ou tool ne sera supprimé.

---

### 3. Le contexte de page ne doit pas forcer le routage

Chaque page pourra publier un contexte différent :

### Pacte

```json
{
  "topic": "pacte_fondateurs",
  "domain": "contract",
  "document_type": "pacte_fondateurs",
  "document_session_id": "...",
  "section_code": "...",
  "clause_code": "...",
  "selected_text": "..."
}
```

### Statuts

```json
{
  "topic": "statuts",
  "domain": "contract",
  "document_type": "statuts",
  "document_session_id": "...",
  "section_code": "...",
  "clause_code": "...",
  "selected_text": "..."
}
```

Mais l’orchestrateur devra comparer le message de l’utilisateur avec le contexte de la page.

Priorité du routage :

```text
1. Intention explicite dans le message
2. Contexte de la page pour les questions relatives
3. Topic de la conversation
4. Routage général
```

Exemples :

| Page | Message | Routage |
| --- | --- | --- |
| Pacte | « Explique cette clause » | ContractAgent + Pacte |
| Pacte | « Explique l’article 5 des statuts » | ContractAgent + Statuts |
| Pacte | « Dois-je faire une analyse RGPD ? » | Agent conformité |
| Statuts | « Que dit la clause de cession ? » | ContractAgent + Statuts |
| Page générale | « Explique l’article 3 des statuts » | ContractAgent + Statuts |
| Page générale | « Explique cette clause » | Demander Pacte ou Statuts |

Le message explicite l’emporte toujours sur le contexte de la page.

Point important : le code actuel route automatiquement vers `contract` dès que `document_type` vaut `pacte_fondateurs` ou `statuts`. Cela devra être corrigé dans l’orchestrateur avant d’intégrer le frontend.

---

# Plan d’implémentation Phase 7

## 7.1 — Corriger le routage contextuel

Modifier :

```text
agents/orchestrator/copilot_agent_service.py
agents/config/prompts.yaml
```

Ajouter :

- un routage qui analyse le message et le contexte ;
- une fonction de résolution du document ciblé ;
- la possibilité de remplacer le `document_type` de la page par celui demandé dans le message ;
- une clarification lorsque le message est ambigu ;
- des tests pour les conflits page/message.

Le contexte de la page sera conserved dans l’historique, mais ne forcera plus le domaine.

---

## 7.2 — Centraliser l’état du Copilot

Modifier :

```text
frontend/src/entrepreneur/context/CopilotContext.tsx
frontend/src/entrepreneur/api/copilotApi.ts
```

Ajouter :

- le contexte de page courant ;
- une méthode `setPageContext()` ;
- une méthode `sendMessage(content, context, tronquerA)` ;
- la création automatique d’une conversation avec le bon `primary_topic` ;
- la conservation des sources ;
- la gestion des messages optimistes et de l’historique.

Le Floating Copilot utilisera cette logique au lieu d’appeler directement l’API.

---

## 7.3 — Créer `Floating_copilot`

Créer :

```text
frontend/src/entrepreneur/components/copilot/Floating_copilot.tsx
```

Le composant sera :

- flottant en bas à droite ;
- présent sur toutes les pages entrepreneur autorisées ;
- masqué sur la page Copilot complète ;
- masqué sur les pages de profil ;
- capable d’afficher le document ou le topic courant ;
- capable d’envoyer le contexte de la page ;
- compatible avec les conversations existantes.

Créer également :

```text
CopilotMessageBubble.tsx
CopilotSources.tsx
```

pourfactoriser le rendu des messages et des sources.

---

## 7.4 — Ajouter un bridge de contexte par page

Créer un hook ou composant :

```text
frontend/src/entrepreneur/hooks/useCopilotPageContext.ts
```

Il permettra à chaque page de publier son contexte au `Floating_copilot`.

Integrer ce bridge dans :

```text
PacteFondateursV2Page.tsx
StatutsSasPage.tsx
```

Puis éventuellement dans :

```text
RgpdDiagnosticPage.tsx
AiActDiagnosticPage.tsx
SectorDiagnosticPage.tsx
PlanActionPage.tsx
Matching...
```

Pour les pages sans contexte particulier, le Floating Copilot continuera à fonctionner comme Copilot général.

---

## 7.5 — Modifier la page Pacte

Dans :

```text
PacteFondateursV2Page.tsx
```

- supprimer uniquement l’ancien rendu du widget Pacte ;
- conserver son code ;
- publier le contexte `pacte_fondateurs` ;
- transmettre la section, la clause et la session active ;
- laisser le Floating Copilot afficher les questions contractuelles.

---

## 7.6 — Modifier la page Statuts

Dans :

```text
StatutsSasPage.tsx
```

- afficher le même Floating Copilot ;
- publier le contexte `statuts` ;
- transmettre la session, la section et la clause actives ;
- ne pas créer de code Pacte spécifique.

---

## 7.7 — Compléter la page Copilot générale

Modifier :

```text
frontend/src/entrepreneur/pages/CopilotPage.tsx
```

- afficher les sources ;
- accepter les messages avec ou sans contexte ;
- conserver l’édition et la troncature de l’historique ;
- utiliser le nouveau routage contextuel ;
- mettre à jour le texte d’accueil.

---

## 7.8 — Sélection de texte dans le PDF

Modifier :

```text
PacteDocumentPreviewV2.tsx
```

Ajouter :

- la capture du texte sélectionné ;
- le callback `onTextSelected` ;
- l’envoi de `selected_text` dans le contexte du message.

Ce texte sera utilisé uniquement pour le message suivant, puis limpi après l’envoi.

---

## 7.9 — Sidebar et conversations

Modifier :

```text
CopilotSidebarConversations.tsx
```

Afficher :

```text
Pacte — Cessions libres
Pacte — Article 1843-4
Statuts — Direction
Question générale
```

La sidebar doit permettre :

- plusieurs conversations Pacte ;
- plusieurs conversations Statuts ;
- plusieurs topics dans une même conversation ;
- le chargement de l’historique seulement à la sélection.

---

## 7.10 — Tests de validation

Tester :

- routage d’une question générale ;
- routage d’une question Pacte ;
- routage d’une question Statuts ;
- question RGPD depuis la page Pacte ;
- question Statuts depuis la page Pacte ;
- question relative avec « cette clause » ;
- question ambiguë ;
- changement de page ;
- changement de conversation ;
- historique persistant ;
- affichage des sources ;
- absence de document ;
- erreur Groq ;
- absence de section active.

Validation technique :

```powershell
cd frontend
npm run lint
npm run build
```

## Ordre d’implémentation

```text
1. Corriger le routage message + contexte
2. Étendre CopilotContext
3. Créer Floating_copilot
4. Créer le bridge de contexte
5. Modifier PacteFondateursV2Page
6. Modifier StatutsSasPage
7. Modifier CopilotPage
8. Modifier la sidebar
9. Ajouter la sélection de texte
10. Tester
```

Le point le plus important est le premier : le Floating Copilot ne doit jamais forcer une question Pacte/Statuts lorsque le message de l’utilisateur porte clairement sur un autre sujet.