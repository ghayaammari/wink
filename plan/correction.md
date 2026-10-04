Oui, j’ai compris. Tu veux simplifier le processus comme suit.

## Processus desired

### 1. Une seule requête de message

Le frontend envoie toujours la même structure :

```json
{
  "content": "Explique cette clause",
  "context": {
    "topic": "pacte_fondateurs",
    "domain": null,
    "document_type": "pacte_fondateurs",
    "document_session_id": null,
    "section_code": "...",
    "clause_code": "...",
    "article_reference": null,
    "selected_text": null
  },
  "tronquer_a": null
}
```

Les champs non disponibles sont simplement `null`.

Le `content` est toujours envoyé.

---

### 2. Le service transmet sans décider

`copilot_service` fait seulement :

```text
recevoir la requête
→ vérifier le projet
→ lire l’historique
→ transmettre le message et le contexte à l’orchestrateur
→ persister la réponse
```

Le service ne choisit pas le domaine.

---

### 3. L’orchestrestrator détecte toujours le domaine à partir du message

L’orchestrateur reçoit :

```text
content
context
```

Mais la détection du domaine commence par :

```text
content
```

Le `context` est transmis, mais ne force pas le domaine.

Exemple :

```text
Page Pacte
content = "Dois-je faire un RGPD ?"
```

 Résultat :

```text
conformite
```

Le `ContractAgent` n’est pas appelé.

---

### 4. Si le domaine est `contract`

L’orchestrateur envoie toujours vers :

```text
ContractAgent
```

Le `ContractAgent` reçoit le contexte original sans modification.

```python
ContractAgent(
    db=db,
    context=context,
)
```

---

### 5. Le `ContractAgent` détecte les conflits

C’est lui qui compare :

```text
document_type du contexte
```

et :

```text
document mentionné dans le message
```

## Exemple de conflit

```text
Context :
document_type = pacte_fondateurs

Message :
"Explique l'article 5 des statuts"
```

Le `ContractAgent` ne change pas le document.

Il ne doit pas passer à `statuts`.

Il doit répondre quelque chose comme :

```text
Tu es actuellement dans le contexte du Pacte de fondateurs.
Ta question mentionne les Statuts.

Je peux t’expliquer les articles du Pacte de fondateurs.
Voici les articles disponibles :
- Article 1
- Article 2
- Article 3
...
```

Donc :

```text
document_type reste pacte_fondateurs
```

et le système ne devine pas.

---

### 6. Si le message correspond au contexte

```text
Context :
document_type = pacte_fondateurs

Message :
"Explique cette clause"
```

Le `ContractAgent` utilise :

```text
pacte_fondateurs
```

Puis il essaie de résoudre :

- `clause_code`
- `section_code`
- `article_reference`
- `selected_text`

---

### 7. Si aucun document n’est fourni

```text
Context :
document_type = null

Message :
"Explique cette clause"
```

Le `ContractAgent` demande :

```text
Cette question concerne le Pacte de fondateurs ou les Statuts ?
```

---

## Règle finale

```text
1. Le content détermine le domaine.
2. Le contexte accompagne toujours la requête.
3. Si le domaine est contract, le ContractAgent est toujours appelé.
4. Le ContractAgent reçoit le document_type sans modification.
5. Le ContractAgent détecte les conflits.
6. Un conflit ne déclenche jamais un changement automatique de document.
7. En cas de conflit, on explique le document courant et on propose ses articles.
```

Pour la conversation :

```text
primary_topic = "general"
```

cela ne doit plus influencer le routage.

La création de conversation devient :

```json
{}
```

et chaque message transporte son propre `context`.

Donc le flux complet sera :

```text
Requête unique
    ↓
copilot_service
    ↓
orchestrateur
    ↓
classification du content
    ↓
domaine non contractuel → agent correspondant
domaine contractuel → ContractAgent
    ↓
ContractAgent compare message + contexte
    ↓
réponse normale ou clarification
```

C’est bien ce que tu veux ?