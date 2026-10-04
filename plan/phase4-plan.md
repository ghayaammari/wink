Je ne commence pas l’implémentation de la Phase 4. Voici le plan corrigé.

# Phase 4 — Expliquer un article du Pacte ou des Statuts

## Objectif

Permettre à l’utilisateur de demander :

```text
« Explique l’article “Cessions libres et Cessions interdites” du Pacte »
```

ou :

```text
« Explique l’article “Dénomination sociale” des Statuts »
```

L’agent doit ensuite :

1. retrouver l’article dans `document_templates` ;
2. récupérer toutes les sections qui lui appartiennent ;
3. récupérer les clauses associées ;
4. récupérer le texte exact et les variables de chaque clause ;
5. expliquer l’article et ses clauses.

Il ne doit pas utiliser `document_generation_sessions`.

---

## 1. Source principale : `document_templates`

La table utilisée sera :

```text
document_templates
```

Chaque ligne représente une section du document.

Informations importantes :

```text
document_type
code_section
ordre
comportement_section
reference_type
reference_id
variantes_candidates
texte_statique
titre_affiche
article_reference
```

Le champ `article_reference` devra être ajouté.

Il contiendra l’identifiant technique de l’article :

```text
"1"
"2"
"3"
"preambule"
```

Il ne contiendra pas le titrelegal.

Le titre sera stocké séparément, par exemple :

```text
article_title = "Cessions libres et Cessions interdites"
```

Dans un premier temps, on pourra réutiliser le `titre_affiche` des lignes `titre_article_*`, mais il faudra vérifier que cette convention est suffisante pour les deux documents.

---

## 2. Comment l’utilisateur pourra identifier l’article

Le resolver acceptera :

```text
« Explique l’article Cessions libres et Cessions interdites »
```

ainsi que :

```text
« Explique l’article 2 du Pacte »
```

### Résolution par titre

On normalisera le titre :

- minuscules ;
- suppression des accents ;
- suppression de la ponctuation ;
- comparaison des espaces.

Puis on recherchera le titre dans les lignes représentant les en-têtes d’articles :

```text
code_section = titre_article_2
titre_affiche = "Article 2 - Cessions libres..."
```

### Résultat attendu

```json
{
  "status": "exact",
  "document_type": "pacte_fondateurs",
  "article_reference": "2",
  "article_title": "Cessions libres et Cessions interdites",
  "code_sections": [
    "titre_article_2",
    "cessions_libres_chapeau",
    "inalienabilite"
  ]
}
```

Si plusieurs articles correspondent :

```json
{
  "status": "ambiguous",
  "candidates": [...]
}
```

L’agent demandera alors confirmation à l’utilisateur.

---

## 3. Source du texte exact des clauses

Le texte exact n’est pas stocké dans `document_templates`.

Il est stocké dans :

```text
contract_clause_library
```

Cette table contient les clauses des deux documents :

```text
document_type = "pacte_fondateurs"
document_type = "statuts"
```

Colonnes importantes :

```text
code_clause
titre_clause
description_clause
texte_clause
variables_requises
source_modele
statut_contenu
```

La relation entre une section et sa clause se fait actuellement via :

```text
document_templates.reference_type
document_templates.reference_id
```

Pour :

```text
reference_type = "contract_clauses_library"
```

le `reference_id` pointe vers :

```text
contract_clause_library.id
```

Le tool devra donc :

```text
DocumentTemplate
        ↓ reference_id
ContractClauseLibrary
        ↓
texte_clause + variables_requises
```

---

## 4. Cas des variants

Certaines sections ne pointent pas directement vers une clause.

Elles utilisent :

```text
variantes_candidates
```

Exemple :

```json
{
  "code_section": "preemption_preference",
  "comportement_section": "variante_obligatoire",
  "variantes_candidates": [
    "preemption_1er_rang_fondateurs_2eme_rang_investisseurs",
    "preference_1er_rang_fondateurs_2eme_rang_investisseurs"
  ]
}
```

Dans ce cas, l’agent ne doit pas inventer la variante choisie.

Il devra :

- retourner les clauses candidates ;
- expliquer leur rôle ;
- demander confirmation si la question ne précise pas laquelle ;
- ne lire aucune valeur depuis `document_generation_sessions`.

---

## 5. Cas des sections statiques

Certaines lignes ne sont pas des clauses :

```json
{
  "comportement_section": "texte_statique",
  "texte_statique": "..."
}
```

Dans ce cas :

- il n’y a pas de `code_clause` ;
- il n’y a pas de `variables_requises` ;
- l’agent explique directement `texte_statique`.

---

## 6. Variables des clauses

Les variables sont stockées dans :

```text
contract_clause_library.variables_requises
```

C’est un JSONB contenant une liste de variables.

Exemple :

```json
[
  {
    "nom": "capital_social",
    "type": "auto_profil_juridique",
    "libelle": "capital social",
    "champ": "capital_social"
  }
]
```

Pour une clause du Pacte, les placeholders peuvent être :

```text
(libellé)
```

Pour les Statuts, ils peuvent être :

```text
(nom_variable)
```

Cette différence est déjà gérée par :

```text
document_renderer_base.py
pacte_fondateurs_renderer.py
statuts_sas_renderer.py
```

La Phase 4 n’a pas besoin de dupliquer ces règles.

L’agorteur devra seulement retourner :

- le nom de la variable ;
- son type ;
- son libellé ;
- son éventuel champ source ;
- les valeurs fournies dans le message, si elles existent.

Sans valeur fournie, il expliquera le rôle général de la variable sans inventer sa valeur.

---

## 7. Tables utilisées

### Tables principales

```text
document_templates
contract_clause_library
clause_validity_criteria
```

### Tables secondaires

```text
content_embeddings
```

pour la recherche textuelle ou sémantique future.

### Tables qui ne seront pas utilisées pour identifier l’article

```text
document_generation_sessions
legal_texts
```

`legal_texts` pourra éventuellement être utilisé plus tard comme source juridique complémentaire, mais pas pour identifier l’article du Pacte ou des Statuts.

---

## 8. Tools à créer

Les tools de la Phase 4 seront réécrits avec la bonne sémantique :

```text
agents/contract_agent_v2/tools/resolve_article_reference.py
agents/contract_agent_v2/tools/list_article_clauses.py
agents/contract_agent_v2/tools/explain_article.py
```

Le premier tool recherchera uniquement dans :

```text
document_templates
```

Le deuxième utilisera :

```text
reference_id
variantes_candidates
```

Le troisième récupérera :

```text
texte_clause
variables_requises
criteres_validite
```

puis appellera l’explication des clauses.

---

## 9. Flow final prévu

```text
Question :
« Explique l’article Cessions libres et Cessions interdites du Pacte »
        ↓
resolve_article_reference
        ↓
document_templates
        ↓
article_reference = "2"
        ↓
sections de l’article 2
        ↓
list_article_clauses
        ↓
contract_clause_library
        ↓
texte_clause + variables_requises
        ↓
explain_clause
        ↓
Synthèse de l’article
```

---

## 10. Tests prévus

```text
- résolution d’un article du Pacte par titre ;
- résolution d’un article des Statuts par titre ;
- résolution par article_reference ;
- article avec plusieurs clauses ;
- article avec une clause optionnelle ;
- article avec plusieurs variantes ;
- article avec texte statique ;
- récupération des variables ;
- aucune utilisation de document_generation_sessions ;
- aucune utilisation de legal_texts pour identifier l’article ;
- article ambigu ;
- article inexistant.
```

## Décision recomendada

Je recommande :

```text
article_reference = identifiant technique
article_title = titre displayed à l’utilisateur
```

L’utilisateur pourra poser sa question avec le titre, mais l’agent utilisera le titre pour trouver `article_reference`, puis cet identifiant pour regrouper les clauses.

La Phase 4 ne commencera pas avant votre validation de ce plan.