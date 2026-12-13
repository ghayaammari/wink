Je n’ai rien modifié. Voici l’explication complète.

# 1. Comment fonctionne actuellement le routage

Le flux actuel est celui-ci :

```text
Frontend
  ↓
copilot_service.send_message()
  ↓
_build_agent_context()
  ↓
answer_message()
  ↓
_contract_context ? ContractAgent
  ↓ sinon
_classifier_domaine()
  ↓
reglementaire / conformite / matching /
matching_investisseur / contract
```

## Étape 1 — Construction du contexte

Dans `backend/entrepreneur/services/copilot_service.py`, la fonction `_build_agent_context()` récupère le contexte envoyé par le frontend.

Elle peut ajouter le `document_type` dans certains cas :

```python
if not payload.get("document_type"):
    topic = payload.get("topic")
    if topic in _CONTRACT_TOPICS:
        payload["document_type"] = topic
```

Par exemple :

```json
{
  "topic": "pacte_fondateurs"
}
```

devient :

```json
{
  "topic": "pacte_fondateurs",
  "document_type": "pacte_fondateurs"
}
```

## Étape 2 — Vérification actuelle du contexte contractuel

Dans `agents/orchestrator/copilot_agent_service.py`, la fonction `_is_contract_context()` retourne `True` si le contexte contient :

```python
domain == "contract"
```

ou :

```python
document_type == "pacte_fondateurs"
```

ou :

```python
document_type == "statuts"
```

ou encore un topic contractuel.

## Étape 3 — Routage actuel

Le code actuel fait ceci :

```python
domaine = (
    "contract"
    if _is_contract_context(context)
    else _classifier_domaine(messages[-1]["content"])
)
```

Concrètement :

### Si le contexte contient Pacte ou Statuts

```text
Quel que soit le message :
→ ContractAgent
```

Par exemple, depuis la page Pacte :

```text
« Dois-je faire une analyse RGPD ? »
```

le routage actuel强制 vers `ContractAgent`, parce que le contexte contient `pacte_fondateurs`.

C’est exactement le problème que tu veux corriger.

### Si aucun contexte contractuel n’est présent

Le message est envoyé à `_classifier_domaine()`.

Ce classifier utilise un prompt Groq avec cinq domaines possibles :

```text
reglementaire
conformite
matching
matching_investisseur
contract
```

Il ne reçoit actuellement ni le contexte de page ni l’historique. Il Analyse uniquement le dernier message.

## Étape 4 — Délégation

Après classification :

```text
reglementaire       → administrative_agent
conformite          → compliance_agent
matching            → matching_copilot
matching_investisseur → matching_investisseur_copilot
contract            → ContractAgent
```

Le `ContractAgent` reçoit alors le contexte de page et utilise notamment :

- `document_type`
- `section_code`
- `clause_code`
- `article_reference`
- `selected_text`

Dans le `ContractAgent`, le `document_type` du contexte est volontairement considéré comme la source de vérité.

---

# 2. Les corrections proposées, expliquées une par une

## A. « Un routage qui analyse le message et le contexte »

### Signification

Le routeur ne doit pas dire :

```text
page Pacte + message RGPD = ContractAgent
```

Il doit comparer :

```text
message utilisateur
+
contexte de la page
```

Le message doit être analysé en premier, le contexte de page servant ensuite de repère pour les questions relatives.

### Exemples

| Contexte page | Message | Résultat souhaité |
|---|---|---|
| Pacte | « Explique cette clause » | ContractAgent + Pacte |
| Pacte | « Dois-je faire une analyse RGPD ? » | Agent conformité |
| Statuts | « Explique cet article » | ContractAgent + Statuts |
| Page générale | « Explique l’article 5 » | Clarification Pacte/Statuts |

### Limite

Cette correction peut être faite dans l’orchestrateur uniquement. Elle ne touche pas :

- `ContractAgent` ;
- les anciens agents ;
- les tools existants ;
- les tables ;
- l’ancien Copilot Pacte.

---

## B. « Une fonction de résolution du document ciblé »

Je propose de reformuler cette idée pour éviter toute hallucination.

Au lieu d’une fonction qui choisit automatiquement un document, on créerait une fonction de vérification :

```text
_verify_document_consistency(message, context)
```

Elle compare uniquement :

- le `document_type` de la page ;
- les mots explicites présents dans le message.

Exemple :

```text
Contexte : pacte_fondateurs
Message : « Explique l’article 5 des statuts »
```

Résultat :

```text
conflit détecté
```

La fonction ne choisit pas automatiquement les Statuts. Elle demande seulement une clarification.

Cette fonction pourrait retourner trois résultats :

```text
match
conflict
not_specified
```

- `match` : le message correspond au document de la page ;
- `conflict` : le message mentionne explicitement un autre document ;
- `not_specified` : le message ne précise aucun document.

C’est plus sûr qu’une fonction qui devinerait le document à partir du texte.

---

## C. « La possibilité de remplacer le document_type de la page »

### Ce que cela voulait dire

L’idée initiale était de faire ceci :

```text
Page : Pacte
Message : « Explique l’article 5 des statuts »

Contexte transmis :
document_type = "statuts"
```

Autrement dit, le message aurait remplacé le document de la page.

### Ton顾虑 est justifié

Je ne recommande pas cette solution.

Risques :

- le message peut être mal interprété ;
- le LLM peut transformer une phrase ambiguë en mauvais document ;
- le `document_type` pourrait être remplacé par une valeur non fiable ;
- le ContractAgent pourrait ensuite chercher une clause dans le mauvais document.

### Décision recommandée

On ne remplace jamais le `document_type` de la page.

Le `document_type` reste la source de vérité.

En cas de conflit, on ne répond pas avec un tool_contractuel :

```text
Tu es actuellement dans le contexte du Pacte de fondateurs,
mais ta question mentionne les Statuts.
Souhaites-tu changer de document ?
```

Ou, depuis une page sans document :

```text
Ta question concerne-t-elle le Pacte de fondateurs ou les Statuts ?
```

Cette solution évite les hallucinations et respecte toujours le contexte réel de la page.

---

## D. « Une clarification lorsque le message est ambigu »

Cette clarification est utile dans trois cas.

### Cas 1 — Document contradictoire

```text
Page : Pacte
Message : article des Statuts
```

Réponse :

```text
Tu es sur la page du Pacte, mais ta question mentionne les Statuts.
Veux-tu parler du Pacte ou des Statuts ?
```

### Cas 2 — Question sans document

```text
Page : page générale
Message : « Explique cette clause »
```

Réponse :

```text
Cette question concerne le Pacte de fondateurs ou les Statuts ?
```

### Cas 3 — Question vague avec contexte contractuel

```text
Page : Statuts
Message : « Explique-le »
```

Dans ce cas, le Statuts peut être utilisé comme contexte, mais seulement si la question est clairement liée à la page. Sinon, une clarification est préférable.

Cette clarification sera produite par l’orchestrateur avant d’appeler un agent. Aucun tool ne sera exécuté.

---

## E. « Des tests pour les conflits page/message »

Ces tests ne modifieront pas le comportement des agents existants. Ils vérifieront uniquement la décision de routage.

Exemples :

```text
Contexte Pacte + question RGPD
→ conformite
```

```text
Contexte Pacte + « Explique cette clause »
→ contract avec Pacte
```

```text
Contexte Pacte + « Explique l’article 5 des statuts »
→ clarification
```

```text
Contexte Statuts + « Quelle est la clause de cession ? »
→ contract avec Statuts
```

```text
Aucune page + « Explique cette clause »
→ clarification Pacte/Statuts
```

```text
Aucune page + question RGPD
→ conformite
```

On mockera le classifier et le `ContractAgent` pour tester l’orchestrateur sans appeler Groq ni la base de données.

---

# 3. Règle finale proposée pour la Phase 7.1

La règle sécurisée sera :

```text1. Le message est analysé en premier.
2. Le contexte de page est utilisé uniquement comme indice.
3. Le message peut outweigh le contexte de page pour le routage vers un autre domaine.
4. Le document_type de la page n’est jamais remplacé.
5. Un conflit document/message produit une clarification.
6. Une question contractuelle liée à la page utilise le document de la page.
7. Une question ambiguë sans document produit une clarification.
8. Aucun tool n’est appelé en cas de conflit.
```

## Point important

La seule correction urgente dans le code actuel est donc :

```python
domaine = (
    "contract"
    if _is_contract_context(context)
    else _classifier_domaine(...)
)
```

Cette logique doit être remplacée par une décision qui :

- ne force pas `contract` uniquement à cause de la page ;
- respecte le message ;
- conserve le `document_type` de la page ;
- demande clarification en cas de conflit.

Je ne commencerai aucune modification tant que cette règle de sécurité sera validée.