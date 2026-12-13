# Corrections du service Pacte de fondateurs — ordre et contenu

> **Objet** : porter sur le **pacte de fondateurs** (`document_type = "pacte_fondateurs"`) les corrections livrées pour le générateur de statuts SAS (service 1.1.4).
> **Source** : `docs/correction-service1.1.4 copy.md` — 5 axes, 17 corrections.
> **Date** : 25/09/2026. **Périmètre** : le pacte. Le service statuts n'est pas modifié, sauf les extractions de code partagé signalées.

Chaque correction est numérotée dans l'ordre à les appliquer. L'ordre est dicté par trois critères, par ordre de poids : **réversibilité** (ce qui se défait d'un revert sans toucher aux données), **dépendances** (ce qui doit exister avant que l'étape suivante ait un sens), **volume**.

---

## Ordre

| # | Correction | Origine statuts | Charge | Risque | Dépend de |
|---|---|---|---|---|---|
| **1** | Masquer les variables automatiques dans le formulaire | 1.3 | 30 min | nul | — |
| **2** | N'afficher « texte fixe » que quand c'est vrai | 5.2 | 30 min | nul | **1** |
| **3** | Supprimer la description répétée sous l'option choisie | 5.1 | 15 min | nul | — |
| **4** | Un seul clic pour « Oui, inclure cette clause » | 5.3 | 1 h | nul | — |
| **5** | Sauter les clauses sans rien à saisir | 1.4 a | 30 min | faible | — |
| **6** | Supprimer les 5 questions en doublon | 1.4 b | 2 h | moyen | — |
| **7** | Empêcher la régression dans le générateur | 1.1 | 1 h | nul | — |
| **8** | Pré-valider le projet avant le parcours | 3 | 5 h | moyen | 5 |
| **9** | Niveaux A — limites chiffrées vérifiées par code | 4.1 | 1 j | moyen | — |
| **10** | Niveau B — garde-fou LLM ciblé et tolérant | 4.2 | 1 j | moyen | **9** |
| **11** | Interdire le double contrôle code + LLM | 4.3 | 30 min | nul | 9, 10 |
| **12** | Erreurs sous le champ, avec proposition | 4.4 | 1 j | moyen | 9, 10 |
| **13** | Numérotation calculée au rendu | 2.1 + 2.4 | 1,5 j | **élevé** | 7, 12 |
| **14** | Un seul titre par bloc | 2.3 | 2 h | moyen | **13** |
| **15** | Renvois : vérification, pas de développement | 2.2 | 30 min | nul | 13 |
| **16** | Clôture, signatures, titre du document | 2.5 | 1 j | moyen | 13 |
| **17** | Validation globale avant génération | reste à faire | 1 j | moyen | 8, 9, 10, 12 |

**Trois contraintes de séquencement :**

- **1 → 2 ensemble.** La correction 1 masque les variables automatiques ; pour `non_concurrence` et `mandataire`, qui n'ont que ça, elle ferait apparaître la fausse note « texte fixe ». Livrées séparément, la 1 crée un bug visible.
- **9 → 10.** Le LLM ne doit jamais recevoir un critère que le code vérifie déjà. Tant que les critères du pacte ne sont pas écrits, cette séparation n'a rien à séparer.
- **12 → 13.** La numérotation réécrit 74 titres du clausier d'un coup. L'avoir fait quand l'affichage des erreurs existe évite de déboguer deux choses en même temps.

**Sans objet pour le pacte** (à ne pas porter) : **1.2** écrans projet (déjà fait, composants partagés) ; **2.2** en tant que développement (les renvois du pacte visent des sections, pas des numéros d'article) ; les **annexes** de statuts ; l'**écran des articles facultatifs** (le pacte a déjà `clause_optionnelle` au fil de l'eau, qui est le bon modèle) ; les types `*_par_associe` (le pacte n'a aucune saisie par associé).

---

# Bloc 1 — L'affichage du formulaire

*Quatre corrections dans un seul fichier front. Aucun appel API, aucune base, aucun PDF. Tout se défait d'un revert. C'est pour ça qu'elles passent en premier : effet visible en 2 minutes, risque nul.*

## Correction 1 — Masquer les variables automatiques dans le formulaire

**Ce qui est faux aujourd'hui** : le préambule du pacte contient 25 variables `auto_*` (dénomination, forme, capital, siège, SIREN, objet, nombre d'actions, valeur nominale, répartitions, poids de participation). Toutes sont lues en base et résolues au rendu. Le formulaire les affiche pourtant **en lecture seule**, en haut de chaque page. Elles surchargent l'écran et font croire qu'il y a quelque chose à faire.

**Correction proposée** : le formulaire rend la liste des variables réellement saisies, pas la liste des variables connues.

`frontend/src/entrepreneur/components/pacteFondateursV2/PacteSectionFormV2.tsx`, ligne 68.

```tsx
// AVANT — ligne 56
const variables = inputVariables(clause)

// APRÈS
const variables = editableVariables(clause)
```

`editableVariables` existe déjà (l. 43-45) et fait exactement le bon filtre : elle exclut `reference_croisee` **et** les types `auto_*`. Elle n'était utilisée que pour `missingRequired` (l. 159), jamais pour le rendu. Le préambule passe de 25 champs en lecture seule à 0.

**Pourquoi les `auto_*` restent visibles dans l'aperçu PDF de droite** : c'est là que l'utilisateur vérifie que la donnée reprise du projet est la bonne. Les retirer aussi serait une perte d'information.

**Comment on vérifie** : sur le préambule, le formulaire est vide et l'aperçu PDF affiche bien « SARL XYZ au capital de 20 000 € ». Aucun `auto_*` n'apparaît plus à gauche.

---

## Correction 2 — N'afficher « texte fixe » que quand c'est vrai

**Ce qui est faux aujourd'hui** : dès qu'une clause n'a pas de variable saisissable, le formulaire affiche « Cette clause est un texte fixe — rien à renseigner ici. Relis-la dans l'aperçu à droite avant de valider. »

Deux problèmes. D'abord, la note est affichée pour **toute** clause sans saisie, y compris les clauses optionnelles que l'utilisateur vient d'aider à choisir — or ce n'est pas automatique, c'est lui. Ensuite, **en appliquant la correction 1, la note apparaîtrait pour deux clauses où elle serait fausse** : `non_concurrence` et `mandataire` n'ont qu'un champ automatique et rien à saisir ; ce n'est pas un texte fixe, c'est une clause dont la seule donnée vient du projet.

**Correction proposée** : la note ne s'affiche que si la clause est obligatoire **et** n'a même pas de variable automatique.

`PacteSectionFormV2.tsx`, lignes 56-67.

```tsx
// AVANT
const variables = inputVariables(clause)
if (variables.length === 0) {
  return <ExplanationBox text="Cette clause est un texte fixe — rien à renseigner ici. Relis-la dans l'aperçu à droite avant de valider." />
}

// APRÈS — la fonction reçoit la section pour connaître l'obligation
const variables = editableVariables(clause)
if (variables.length === 0) {
  const aDesAuto = clause.variables_requises.some((v) => v.type.startsWith("auto_"))
  const estFacultative = section.comportement_section === "clause_optionnelle"
  if (estFacultative || aDesAuto) {
    return null
  }
  return <ExplanationBox text="Cette clause est un texte fixe — rien à renseigner ici. Relis-la dans l'aperçu à droite avant de valider." />
}
```

`ClauseVariableForm` doit donc recevoir la section en plus de la clause ; `section.obligatoire` et `section.comportement_section` sont déjà exposés par `SectionStateRead` (le composant les utilise ligne 164).

**Effet secondaire** : les 9 sections `mention_obligatoire` sans aucune variable (`exclusivite`, `confidentialite`, `adhesion_engagement_contractuel`, `notifications`, `force_executoire`, `stipulations_diverses`, `decisions_organe_quorum`, `non_concurrence`, `mandataire`) disparaîtront du parcours à la correction 5. La note ne subsiste que pour les cas réellement fixes.

**Comment on vérifie** : `non_concurrence` et `mandataire` n'affichent ni champ ni note. Une clause optionnelle choisie n'affiche plus « texte fixe ».

---

## Correction 3 — Supprimer la description répétée sous l'option choisie

**Ce qui est faux aujourd'hui** : dans un groupe de variantes, quand l'utilisateur a choisi une option, sa description est affichée **deux fois** : dans la carte sélectionnée, puis dans un encadré bleu juste en dessous.

Le pacte n'a **aucune** sous-variante (`sous_variantes_candidates` est vide partout). Donc `sousClause` vaut toujours `candidat`, et la description affichée en double est systématiquement celle de la carte. Le doublet touche les 5 groupes de variantes de l'Article 2, 3, 5, 6 et 8, soit **22 options au total**.

**Correction proposée** : supprimer l'encadré. L'explication générale de la section, en haut du formulaire, est conservée.

`PacteSectionFormV2.tsx`, lignes 330-332 — supprimer entièrement :

```tsx
{sousClause && sousClause.description_clause && (
  <ExplanationBox text={sousClause.description_clause} />
)}
```

**Comment on vérifie** : choisir « Clause de shotgun » à l'Article 6 affiche la description une seule fois, dans la carte.

---

## Correction 4 — Un seul clic pour « Oui, inclure cette clause »

**Ce qui est faux aujourd'hui** : pour une clause facultative sans rien à remplir, il faut cliquer « Oui, inclure cette clause », lire une note, puis cliquer « Valider cette clause ». Le second clic n'apporte rien.

**9 des 21 clauses facultatives du pacte sont dans ce cas** : `cession_libre_heritiers`, `cession_libre_fonds_lie_investisseur`, `cession_libre_fonds_lie_investisseur_solidarite`, `cession_libre_exercice_droits`, `inalienabilite_fondateurs_seuls_sauf_accord_investisseurs`, `inalienabilite_fondateurs_partielle_plafond_sauf_accord_investisseurs`, `priorite_financement_ulterieur`, `non_dilution_investisseurs`, `promesse_leaver_realisation`.

**Correction proposée** : quand la clause n'a rien à saisir, le bouton « Oui, inclure cette clause » enregistre et passe directement à la section suivante. « Valider cette clause » ne reste affiché que si la clause a des champs.

`PacteSectionFormV2.tsx`, lignes 224-268.

```tsx
// AVANT — ligne 227
onClick={() => setInclusChoice(true)}

// APRÈS
onClick={() => {
  setInclusChoice(true)
  if (editableVariables(clause).length === 0) {
    onSubmit({ inclus: true, valeurs: {} })   // enregistre ET avance
  }
}}
```

Et le bouton « Valider cette clause » (l. 261-266) reste conditionné à `editableVariables(clause).length > 0` — il ne sert plus que pour les clauses qui ouvrent des champs.

**Pas de câblage supplémentaire nécessaire** : `handleSubmitSection` recharge déjà la section courante après l'enregistrement. Contrairement aux statuts, le pacte n'a pas d'écran de facultatifs qui interrompt la séquence.

**Comment on vérifie** : « Oui, inclure cette clause » mène à la section suivante en un clic ; le bouton « Valider cette clause » est absent sur ces 9 écrans.

---

# Bloc 2 — Le parcours

## Correction 5 — Sauter les clauses sans rien à saisir

**Ce qui est faux aujourd'hui** : l'utilisateur doit cliquer « Valider cette section » sur des écrans qui ne présentent aucun champ. Le pacte a **9 sections `mention_obligatoire` sans rien à demander** : `exclusivite`, `confidentialite`, `adhesion_engagement_contractuel`, `notifications`, `force_executoire`, `stipulations_diverses`, `decisions_organe_quorum`, `non_concurrence`, `mandataire`. Les 11 sections `texte_statique` sont déjà sautées ; il reste ces 9.

**Correction proposée** : générer automatiquement la réponse d'une section obligatoire qui n'a strictement rien à demander, au lieu de la poser.

`backend/entrepreneur/services/document_generation_service.py`, lignes 337-345.

```python
# AVANT
        # Étape 3 de la refonte (24/09/2026) : statuts uniquement pour l'instant
        # -- le pacte garde son comportement (clic "Valider" sur chaque
        # section), aucun changement non demandé sur un service déjà livré.
        # Pour l'étendre au pacte : retirer cette condition, rien d'autre.
        if est_statuts:
            auto = _reponse_auto_si_rien_a_saisir(db, session, section)
            if auto is not None:
                _set_reponse(session, section.code_section, auto)
                continue

# APRÈS
        # Le pacte est concerné depuis le 25/09/2026 : 9 de ses
        # `mention_obligatoire` n'ont rien à demander.
        auto = _reponse_auto_si_rien_a_saisir(db, session, section)
        if auto is not None:
            _set_reponse(session, section.code_section, auto)
            continue
```

Le commentaire du code disait déjà quoi faire. C'est bien la seule modification nécessaire.

**Vérifié** : `_reponse_auto_si_rien_a_saisir` appelle `_selections_requises` (l. 232), importé de `statuts_sas_resolvers`. Cette fonction ne teste que les types `auto_identite_associe`, `texte_par_associe` et `nombre_par_associe` — **aucun n'existe dans le clausier du pacte** — donc elle renvoie `{}` et ne fait rien. Le garde-fou « un choix d'associé reste une question » reste ainsi actif pour le jour où le pacte en introduira un.

**Ce que ça ne change pas** : le PDF est identique. Une donnée automatique manquante part toujours en `(… non renseigné)` sans que l'utilisateur la voie. C'est exactement ce que la correction 8 vient réparer.

**Effet secondaire** : la barre de progression se recalcule correctement. Aujourd'hui les 11 sections `texte_statique` sont invisibles dans `total_sections_estime`, ce qui le fait « baisser » en cours de parcours.

**Comment on vérifie** : un parcours où toutes les clauses facultatives sont refusées va de « Commencer » à « Finaliser » sans afficher une seule page de formulaire.

---

## Correction 6 — Supprimer les 5 questions en doublon

**Ce qui est faux aujourd'hui** : dans 5 clauses, l'utilisateur saisit deux fois la même durée. Le premier champ la demande, le second — libellé « …, rappel » ou « …, second renvoi » — la redemande.

**Ce n'est pas une question de confort, c'est un risque juridique** : deux nombres différents pour le même délai dans le même article, c'est un vice de rédaction. Et le mot « rappel » du libellé n'a aucun sens pour l'utilisateur, qui ne sait pas de quel premier délai il s'agit.

**Les 6 paires repérées, et ce qu'il faut en faire :**

| Clause | Second champ | Verdict |
|---|---|---|
| `preference_groupe_fondateurs_en_priorite` | `…_rappel_second_renvoi` | **Doublon** — le texte dit « à l'expiration du délai **susvisé** de (N) jours » |
| `sortie_forcee_reciproque` | `delai_cession_fondateurs_apres_notification_rappel` | **Doublon** — « dans le délai de (N) jours **susvisés** » |
| `preemption_sans_rang_entre_tous_associes_partiel` | `…_rappel` | **Doublon** — « à compter de l'expiration du délai de (N) jours **ci-dessus** » |
| `preemption_1er_rang_investisseurs_2eme_rang_fondateurs_partiel` | `…_rappel` | **Doublon** — « du délai de (N) jours **ci-dessus** » |
| `preemption_1er_rang_fondateurs_2eme_rang_investisseurs_partiel` | `…_rappel` | **Doublon** — même délai de 2ᵉ rang, mentionné deux fois à la suite |
| `clause_liquidite` | `ordinal_anniversaire_reunion_investisseurs_rappel` | **Pas un doublon** — voir plus bas |

**Le cas particulier de `clause_liquidite` (Article 7.4)** : les deux anniversaires ne sont pas le même nombre.

- 7.4.2 : « la Majorité des Associés Investisseurs pourra **à compter du** (Nᵉ) anniversaire de la date des présentes, demander une réunion » → c'est une **date d'ouverture** d'un droit.
- 7.4.3 : « à défaut d'Événement de Liquidité intervenu **au plus tard le** (Nᵉ) anniversaire » → c'est une **date limite**.

Si on les fusionne, on écrit que le droit s'ouvre et se ferme le même jour. **Il faut laisser ces deux champs distincts** et supprimer seulement le mot « rappel » du libellé, qui ne veut rien dire. C'est une correction de libellé, pas de logique.

**Correction proposée pour les 5 doublons** : ne pas créer de mécanisme nouveau. Le générateur accepte déjà `occurrences_attendues` et `_render_clause_texte` remplace **toutes** les occurrences d'un placeholder. Il suffit de donner le **même libellé** aux deux emplacements dans le texte et de ne déclarer la variable qu'une fois.

Dans `backend/shared/knowledge_base/scripts/data/pacte_fondateurs/decisions_articles.json`, pour `preference_groupe_fondateurs_en_priorite` :

```jsonc
// AVANT : deux variables, deux libellés différents
{ "nom": "delai_d_exercice_du_droit_de_preference_par_les_autres_associes_fondateurs",
  "libelle": "délai d'exercice du droit de préférence par les autres Associés Fondateurs" },
{ "nom": "delai_d_exercice_du_droit_de_preference_par_les_autres_associes_fondateurs_rappel_second_renvoi",
  "libelle": "délai d'exercice du droit de préférence par les autres Associés Fondateurs -- rappel, second renvoi" }

// APRÈS : une seule variable, deux occurrences dans le texte
{ "nom": "delai_d_exercice_du_droit_de_preference_par_les_autres_associes_fondateurs",
  "libelle": "délai d'exercice du droit de préférence par les autres Associés Fondateurs",
  "occurrences_attendues": 2 }
```

Et dans `texte_clause`, le second placeholder `(délai d'exercice … -- rappel, second renvoi)` devient `(délai d'exercice du droit de préférence par les autres Associés Fondateurs)`.

**Le filet existe déjà** : `valider_article` (l. 178-186 du générateur) refuse de produire si le compte d'occurrences ne correspond pas à `occurrences_attendues`. Une erreur de reste est donc impossible à passer.

**Effet** : 5 champs en moins sur les articles 3, 5 et 7, dont `preemption_preference` — la section la plus lourde du pacte, 11 candidats dont un à 11 variables.

**Comment on vérifie** : le générateur et le seed passent ; dans le formulaire, à l'Article 3, chaque délai n'est demandé qu'une fois ; le PDF contient deux fois le même nombre.

---

## Correction 7 — Empêcher la régression dans le générateur

**Ce qui est faux aujourd'hui** : rien n'empêche le retour des problèmes corrigés. Les corrections 6, 9, 10 et 13 modifient toutes le clausier ; chacune peut réintroduire silencieusement ce qu'une précédente a supprimé.

**Correction proposée** : un garde-fou dans le générateur, qui refuse de produire les JSON si une donnée déjà connue du projet est déclarée comme saisie libre.

`backend/shared/knowledge_base/scripts/pacte_fondateurs/generate_pacte_fondateurs_v2.py` — ajouter la table, sur le modèle de `generate_statuts_sas_v2.py` l. 190-215 :

```python
# Données déjà présentes dans `project_legal_profiles` ou `project_associates` :
# elles ne doivent JAMAIS être redemandées dans le pacte, sous peine de
# contradiction (capital 10 000 € dans le projet, 20 000 € dans le pacte).
VARIABLES_DONNEES_PROJET = {
    ("preambule_avec_investisseurs", "denomination_sociale"): {"auto_nom_societe"},
    ("preambule_avec_investisseurs", "capital"):            {"auto_profil_juridique"},
    ("preambule_avec_investisseurs", "siege_social"):        {"auto_siege_social"},
    # … idem pour `preambule_sans_investisseurs` et `non_concurrence`
}
```

et dans `valider_article`, un refus explicite nommant la clause et la variable.

**Bonne nouvelle** : le pacte a déjà ses 25 variables `auto_*` correctement typées. Il ne manque que la **règle**, pas le retypage. Cette correction est courte et pose le filet avant les trois gros lots de données qui suivent.

**Les deux regex de rejet des numéros écrits en dur sont volontairement reportées à la correction 13**, au moment où le clausier sera nettoyé : les activer avant ferait échouer le générateur.

**Comment on vérifie** : déclarer `capital` en `type: "nombre"` dans le préambule fait échouer le générateur avec un message nommant la clause et la variable.

---

# Bloc 3 — La qualité des données

## Correction 8 — Pré-valider le projet avant le parcours

**Ce qui est faux aujourd'hui** : on peut commencer la rédaction avec un projet incomplet. Le préambule reprend 12 données du profil juridique et la répartition des associés automatiquement ; si l'une manque, elle part dans le PDF en `(… non renseigné)` et l'utilisateur ne le découvre qu'à la fin — après avoir rempli 40 écrans.

Pire : ces données ne sont **jamais demandées** pendant le parcours. Il n'y a donc aucun moment où l'utilisateur pourrait les corriger.

**Correction proposée** : au clic sur « Commencer », vérifier que tout ce que le pacte lira automatiquement est présent, et proposer un lien vers la bonne page pour le compléter.

L'**infrastructure existe déjà** : la route `GET /{project_id}/document-generation/{document_type}/prevalidation` (router l. 126), le schéma `PrevalidationRead`, et le client `getPrevalidation` côté front. Il n'y a que le cœur à écrire.

**a. Nouveau module** `backend/entrepreneur/services/pacte_fondateurs_prevalidation.py`, sur le modèle de `statuts_sas_prevalidation.py`, format de retour `{code, message, page}` identique. Contrôles spécifiques au pacte :

- **profil juridique** — dénomination, forme juridique, objet, capital, nombre d'actions, valeur nominale, siège, lieu d'immatriculation, SIREN, et cohérence capital = actions × nominale. Ces 9 données alimentent le préambule.
- **parties au pacte** — au moins un associé `est_partie_au_pacte_fondateurs`, et **au moins un fondateur** : `_render_identification_parties_v2` rejette un pacte sans partie.
- **identité complète** — c'est elle qui s'imprime dans l'en-tête. Personne physique : nom, adresse, date et lieu de naissance. Personne morale : dénomination, forme, siège, SIREN, représentant.
- **cohérence de la liste** — `necessite_investisseurs` et `necessite_absence_investisseurs` supposent que `est_partie_au_pacte_fondateurs` est stable. Un associé marqué partie au pacte mais dont l'identité est incomplète fait disparaître une partie du préambule.

**b. Brancher** — `document_generation_service.prevalider()` l. 523 remplace le court-circuit actuel :

```python
# AVANT
if document_type != DOCUMENT_TYPE_STATUTS:
    return {"pret": True, "problemes": []}

# APRÈS — le message du 422 de la correction 9 aussi doit être paramétré
if document_type == DOCUMENT_TYPE_STATUTS:
    problemes = prevalider_statuts(db, project_id, siege_formate)
elif document_type == "pacte_fondateurs":
    problemes = prevalider_pacte(db, project_id)
else:
    return {"pret": True, "problemes": []}
```

**c. Écran** `frontend/src/entrepreneur/components/pacteFondateursV2/PactePrevalidationStep.tsx`, fork de `StatutsPrevalidationStep.tsx` (81 lignes) : problèmes regroupés par page, bouton « Compléter → » vers la bonne page, « Vérifier à nouveau ». Les pages à lier sont `/mon-projet/informations-legales` et `/mon-projet/equipe-capital` — pas de page Dirigeants ici, le pacte n'a pas de dirigeant désigné.

**d. Page** `PacteFondateursV2Page.tsx` — ajouter `"prevalidation"` à l'union `Phase` (l. 33).

**Point d'ordre impératif** : la pré-validation doit s'exécuter **après** `handleConfirmFounders` (l. 135), pas au clic sur « Commencer ». Le choix fondateur/investisseur modifie `est_fondateur`, donc la liste des parties. Vérifier avant ce choix produit un faux positif sur tous les projets ayant des investisseurs.

**Comment on vérifie** : un projet dont un associé n'a pas d'adresse complète voit apparaître la pré-validation avant la première page de formulaire, avec « Compléter → » vers Équipe & capital ; après correction, « Vérifier à nouveau » passe et le parcours démarre.

---

## Correction 9 — Niveaux A : les limites chiffrées vérifiées par du code

**Ce qui est faux aujourd'hui** : le pacte a **4 critères de validité**, dont un seul est numérique — et il ne s'exécute pas, parce qu'il ne dit pas quel champ il vise :

```json
{ "type_critere": "duree_maximale",
  "valeur_limite": { "unite": "annees", "max": 10 },
  "base_legale": "Article L. 227-13 du Code de commerce (SAS) -- clause d'inaliénabilité limitée à 10 ans.",
  "code_clause": "inalienabilite_fondateurs_partielle_plafond" }
```

`critere_verifiable_par_code` exige un champ cible (`variable`, `variables` ou `jour_variable`). Sans lui, la règle des 10 ans est **décrite mais jamais appliquée** — on peut saisir 30 ans. Les 3 autres critères (`prix_determinable`) n'ont pas de cible numérique : ils sont destinés au niveau B.

Pendant ce temps, le pacte fait saisir **120 nombres** (dont ~110 délais), 16 durées et 5 montants, sans une seule borne.

**Le moteur existe déjà et il est agnostique** : `statuts_sas_regles_validite.py` ne connaît que `variables_requises`, `criteres` et `valeurs`. Il n'y a **aucun nouveau module de règle** à écrire. Le travail, c'est une porte à ouvrir et des critères à écrire.

**Correction proposée, en 5 temps :**

**a. Ouvrir la porte** — `document_generation_router.py` l. 239 :

```python
# AVANT
if document_type != DOCUMENT_TYPE_STATUTS or body.inclus is False:
    return

# APRÈS
if document_type not in _DOCUMENTS_A_REGLEES or body.inclus is False:
    return
```

avec `_DOCUMENTS_A_REGLEES = {DOCUMENT_TYPE_STATUTS, "pacte_fondateurs"}` en tête de module. Le message du 422 « … ne respectent pas les règles des statuts » (l. 259) devient paramétré par `document_type` — sinon le pacte affichera « les règles des statuts ».

**b. Réparer le critère déjà écrit** — ajouter la cible dans `pacte_fondateurs_validity_criteria_v2.json`. La variable existe déjà dans la clause `inalienabilite_fondateurs_partielle_plafond` :

```json
"valeur_limite": { "unite": "annees", "max": 10, "variable": "duree_maximale_inalienabilite" }
```

**c. Écrire les règles, par ordre de valeur :**

| | Règle | Variables | Pourquoi |
|---|---|---|---|
| a | `min: 1` | les ~110 `delai_*` en `nombre` | un délai de 0 ou négatif n'a pas de sens ; aujourd'hui il passe |
| b | `max: 100` | `seuil_*`, `pourcentage_*` (dont `pourcentage_plafond_cession_cumulee`) | un seuil à 150 % est impossible |
| c | comparaison entre 2 champs | délai de décision ≤ délai de réalisation ; délai d'exercice ≤ délai de caducité | déjà supporté par `min_variable` / `max_variable` |
| d | `min: 1` | les 16 `duree` | **le module ne couvre pas `duree`** dans sa règle « jamais négatif » (l. 279 : seulement `nombre`, `montant`, `nombre_par_associe`) |
| e | `min: 0` | les 5 `montant_veto_*` | un montant de veto négatif n'a pas de sens |
| f | laisser au niveau B | les 3 `prix_determinable` | pas de cible numérique, `critere_verifiable_par_code` renvoie `False` |

**d. Un display minimal, sinon le 422 est invisible** — c'est le point de vigilance. Le pacte n'a aujourd'hui qu'un bandeau global. Créer `PacteReglesNotice.tsx`, fork de `StatutsReglesNotice.tsx` (65 lignes) : « 2 champs à corriger ↑ » et « 1 point à vérifier · Continuer quand même ». **La ligne de résumé seule suffit pour cette étape** ; l'affichage détaillé par champ arrive à la correction 12.

`SectionAnswerSubmit.confirmer_avertissements` (schéma l. 158) et le type `RegleProbleme` côté client existent déjà : rien à ajouter.

**Comment on vérifie** : saisir `0` dans n'importe quel champ « délai » du pacte donne « Minimum : 1 jour » ; saisir `12` dans `duree_maximale_inalienabilite` est refusé avec la mention de l'article L. 227-13 ; un avertissement seul laisse passer avec « Continuer quand même ».

---

## Correction 10 — Niveau B : un garde-fou LLM ciblé et tolérant aux pannes

**Ce qui est faux aujourd'hui** : `_run_guardrail_on_free_text` (router l. 340) envoie **chaque** champ de type `texte` au LLM, avec un prompt qui parle de « pacte d'associés » mais **sans le texte de la clause**. Un champ sans sa clause n'a aucun sens à juger. Le résultat est mesuré sur le clausier : **9 variables `texte`, aucune marquée** — donc les 9 passent, et **1 appel Groq par champ**, sans cache.

Quatre de ces neuf ne devraient jamais être jugées :

| Champ `texte` | Verdict |
|---|---|
| `formule_determination_prix_rachat_retrait_sans_condition` | à juger — formule de prix (critère `prix_determinable` associé) |
| `formule_determination_prix_rachat_retrait_conditionnel` | à juger — idem |
| `evenements_declenchant_droit_retrait` | à juger — texte à portée juridique |
| `decisions_a_majorite_speciale` | à juger — liste des décisions à majorité renforcée |
| `date_limite_justification_annuelle` | à juger |
| `ville_tribunal_competent` | **à sortir du LLM** — une ville n'a aucun risque juridique |
| `lieu_signature_pacte` | **à sortir du LLM** — un lieu |
| `nom_investisseur_concerne_ratchet` | **à sortir du LLM** — un nom |
| `nom_projet_concerne_ratchet` | **à sortir du LLM** — un nom |

Et le pire : à l. 371-375, une panne de Groq renvoie un **503**, ce qui **bloque la saisie**. Un service externe en panne ne doit pas empêcher de rédiger.

**Correction proposée :**

**a.** `agents/contract_agent/pacte_clause_guardrail_service.py` — copier `statuts_clause_guardrail_service.py` (140 lignes) : `construire_champs`, `construire_autres_valeurs`, `check_pacte_section`, cache `_CACHE_MAX = 512`, **un seul appel par section**, et **le texte de la clause dans le prompt** — c'est ce qui manque aujourd'hui et qui produit les faux positifs.

**b.** `agents/config/prompts.yaml` — clé `contract_agent.pacte_clause_guardrail` : « ne juge ni le style ni l'orthographe », « en cas de doute, autorise », et la consigne de reformuler le champ seul.

**c.** `agents/config/llm_config.yaml` — clé `contract_agent.pacte_clause_guardrail`, même modèle, `temperature: 0`.

**d.** Une panne ne bloque plus. Renvoyer les champs non vérifiés, enregistrés en `controle_juridique_en_attente` dans la réponse de section — le chemin existe déjà (`submit_section` l. 417) et la correction 17 les repassera au filet final.

**e.** Marquer `controle_juridique: true` sur les 5 variables retenues dans `decisions_articles.json`.

**f.** `document_generation_router.py` — remplacer l'appel l. 365-384 par un appel ciblé aligné sur `_run_guardrail_statuts` (l. 271), en filtrant les critères avec `critere_verifiable_par_code` pour que le LLM ne reçoive jamais un critère déjà contrôlé par le code.

**Effet secondaire attendu** : le coût passe de N appels par section à 1, et seulement pour ~4 sections du pacte au lieu de 9.

**Comment on vérifie** : saisir une ville dans `ville_tribunal_competent` ne déclenche aucun appel LLM ; couper Groq ne bloque plus la saisie et les champs sont marqués « à vérifier » ; la même saisie deux fois ne coûte qu'un appel.

---

## Correction 11 — Interdire le double contrôle code + LLM

**Ce qui est faux aujourd'hui** : rien n'empêche un champ d'être jugé à la fois par une règle numérique et par le LLM. Les deux verdicts peuvent se contredire — le code dit « 12 est trop grand », le LLM dit « c'est correct ».

**Correction proposée** : le générateur refuse un champ qui serait à la fois ciblé par un critère vérifiable par code **et** marqué `controle_juridique`. Et `controle_juridique` est refusé sur un type autre que `texte`.

`generate_pacte_fondateurs_v2.py`, dans `valider_article` — port de `generate_statuts_sas_v2.py` l. 276-318.

**Où** : il faut croiser les variables de la clause avec ses critères de validité. Aujourd'hui le générateur du pacte traite variables et critères séparément ; il faut les réunir, sur le modèle de la version statuts.

**Comment on vérifie** : ajouter `controle_juridique: true` sur une variable déjà ciblée par un critère `min`/`max` fait échouer le générateur.

---

## Correction 12 — Les erreurs sous le champ, avec proposition

**Ce qui est faux aujourd'hui** : quand une saisie est refusée, un bandeau rouge s'affiche sous le formulaire, avec le motif. L'utilisateur ne voit pas **quel champ** corriger, et doit relire la clause pour le retrouver. Il n'y a ni ligne courte, ni base légale consultable, ni proposition de reformulation.

**Correction proposée** : chaque erreur s'affiche **sous son champ**, et il ne reste qu'une ligne de résumé sous le bouton.

Les deux composants existent, mais dans `components/statutsSas/` et avec « les statuts » écrit dedans. **Il faut les extraire**, pas les copier — sinon le travail est perdu à la prochaine correction.

1. **Extraire** `StatutsChampAlerte.tsx` (89 lignes) et `StatutsReglesNotice.tsx` (65 lignes) vers `frontend/src/entrepreneur/components/documentGeneration/`, paramétrés par le nom du document. Laisser des ré-exports dans `statutsSas/` pour ne pas casser la page statuts.

2. **Utiliser** dans `PacteSectionFormV2` : bordure rouge (bloquant) ou orange (avertissement) sous le champ, une **ligne courte** (« Minimum : 1 jour »), puis « Détails ▾ » qui déplie le message complet, la base légale et — pour le LLM — la **proposition conforme** avec le bouton « Utiliser cette proposition » qui remplit le champ.

3. **Sous le bouton**, une seule ligne : « 2 champs à corriger ↑ » (le clic ramène au premier champ) ou « 1 point à vérifier · Continuer quand même ».

4. **Dans `PacteFondateursV2Page`**, porter `handleChampModifie` de `StatutsSasPage.tsx` l. 100-114 : l'erreur d'un champ **disparaît dès qu'on le modifie**. Plus le défilement et le placement du curseur sur le premier champ en faute.

5. **Éliminer le doublon** : la règle « jamais négatif » ne doit pas s'appliquer à un champ qui a déjà un minimum. C'est déjà géré côté backend par `_variables_avec_minimum` (l. 243) — à vérifier une fois les critères de la correction 9 écrits.

6. **Mettre à jour `PacteGuardrailNotice`** : il ne sert plus qu'aux refus sans `problemes`, comme c'est déjà le cas pour `StatutsSasPage` l. 467.

**Comment on vérifie** : une saisie hors borne affiche l'erreur sous le champ concerné et non dans un pavé sous le bouton ; la modifier fait disparaître l'erreur ; « Utiliser cette proposition » remplit le champ.

---

# Bloc 4 — Le rendu du document

## Correction 13 — La numérotation calculée au rendu

**Ce qui est faux aujourd'hui** : les numéros d'article et de clause sont **écrits en dur dans le clausier**. Or les articles présents dépendent des choix de l'utilisateur. Résultat sur un PDF réel du pacte :

- **Un trou** : l'Article 10 va de `10.1` à `10.7`, puis `10.9` et `10.10`. **10.8 n'existe pas** dans le clausier, et le numéro est figé.
- **Des incohérences de données** : `Article 1 - Objet du pacte…` (tiret demi-cadratin) et `Article 1 – Objet du pacte…` (cadratin) sur deux sections du même article ; `Article 9. Engagements…` avec un point au lieu d'un tiret.
- **74 titres concernés** : 44 `titre_affiche` de section + 30 `titre_clause`.

**Correction proposée : les numéros ne sont jamais écrits dans le clausier, ils sont calculés au rendu à partir des articles réellement présents.**

**a. Débruiter le clausier** (`decisions_articles.json`) :
- ramener les 44 `titre_affiche` et les 30 `titre_clause` à l'intitulé seul (« Cessions libres », pas « 2.1 Cessions libres ») ;
- passer les 9 sous-titres écrits en dur dans les textes (`3.1`, `3.2`, `3.3`, `6.1`, `8.2`, `8.3`) en **`§ Titre`**, le marqueur déjà prévu par `_SOUS_TITRE_RE` ;
- corriger les tirets incohérents ;
- **cas `9.5.1` / `9.5.2`** : la Promesse Leaver est numérotée sur deux niveaux. Le module actuel n'en gère qu'un. Deux voies : ajouter un second niveau, ou accepter ces deux numéros en dur par dérogation explicite. **C'est une décision à trancher** (voir §Décisions).

**b. Verrouiller** — activer dans `generate_pacte_fondateurs_v2.py` les regex `ARTICLE_EN_DUR_RE` et `SOUS_NUMERO_EN_DUR_RE` (port de `generate_statuts_sas_v2.py` l. 218-219, appliquées l. 266-272). Une fois en place, plus aucun numéro ne peut revenir.

**c. Généraliser le module** — `statuts_sas_numerotation.py` (123 lignes) est presque déjà générique. Le déplacer vers `backend/entrepreneur/services/document_numerotation.py` :
- `numeros_articles()` est déjà correct ;
- `articles_par_section()` déduit l'article du préfixe `titre_article_N` → **fonctionne tel quel pour le pacte** (sections `titre_article_1` à `titre_article_10`) ; les sections sans article (`preambule`, `identification_des_parties`) sont déjà exclues par le test `article.isdigit()` ;
- `SECTIONS_HORS_ARTICLE` reste un paramètre du document — c'est la clôture des statuts, le pacte n'en a pas.

**d. Câbler** :
- `document_generation_service._numeros_articles_statuts()` l. 462 → `_numeros_articles(db, session)` acceptant les deux `document_type` ;
- `_assemble_document_blocks` l. 2044 : passer `numeros` à `numeroter_blocs` pour le pacte aussi ;
- `_nom_article_courant()` l. 476 : l'en-tête du formulaire affiche le numéro calculé, comme les statuts.

**Ce que ça corrige au passage** : `_formater_montants_saisis` et `_formater_dates_saisies` ne sont appliqués que si `numeros is not None`. Le pacte affiche donc aujourd'hui `20000.00` au lieu de `20 000`, et `2026-10-01` au lieu de `01/10/2026`. Le débranchement du point d corrige les deux d'un coup.

**Comment on vérifie** : un PDF réel ne présente plus ni trou, ni doublon, ni tiret incohérent ; le formulaire et le PDF affichent le même numéro ; le générateur refuse un numéro écrit en dur.

---

## Correction 14 — Un seul titre par bloc

**Ce qui est faux aujourd'hui** : le chemin générique de `_assemble_document_blocks` (l. ~2218) met `"titre": section.titre_affiche` sur **tous** les blocs. Il en résulte que :

- le **titre de l'Article 1 s'imprime deux fois** : une fois comme titre en attente (`titre_article_1`), une fois comme titre de corps (`article_1_objet_definitions`, qui n'est pas un `titre_article_` et donc est ajouté directement) — avec les deux tirets différents ;
- chaque clause réaffiche son numéro et son intitulé sous le titre d'article déjà imprimé (« Article 2 - Cessions libres… » puis « 2.1 Cessions libres »).

**Correction proposée** : seuls les titres d'article sont imprimés. Le `numeroter_blocs` du module de numérotation le fait déjà pour les statuts — étape 2 de la fonction : `bloc["titre"] = None` pour tout bloc qui n'est pas un titre d'article ni un placeholder.

**Où** : dans `numeroter_blocs` (`statuts_sas_numerotation.py` l. 115-116) dès lors que le module est généralisé. Les blocs `placeholder` (section en cours de saisie, aperçu) **gardent** leur titre : il indique ce qui est en train d'être rédigé.

**Correction 13-bis, dans la foulée** : l'Article 1 étant entièrement `texte_statique` et sans contenu interactif, son titre est émis par une section `titre_article_1` **et** par `article_1_objet_definitions`. Il faut supprimer le `titre_affiche` de cette seconde section dans le clausier, sinon le doublon persiste même après l'étape 2 de `numeroter_blocs` (qui ne retire que les titres de bloc, pas ceux écrits dans le texte).

**Comment on vérifie** : le titre de l'Article 1 n'apparaît qu'une fois dans le PDF ; plus aucun libellé de formulaire sous un titre d'article.

---

## Correction 15 — Les renvois : vérification, pas de développement

**Ce qui est faux aujourd'hui** : rien. C'est la seule correction du lot statuts qui **ne se transpose pas**.

**Pourquoi** : le correctif 2.2 des statuts traduit un renvoi « visé à l'article 22 » du numéro logique du modèle vers le numéro affiché. Les renvois du pacte ne visent pas des numéros d'article : ce sont des `reference_croisee` avec `resout_depuis_section` et `valeurs_par_clause` — ils pointent vers des **sections**, dont la valeur est recopiée telle quelle. Il n'y a donc aucun numéro à traduire.

**Correction proposée** : ne rien développer, **mais vérifier**. Un contrôle sur les 61 `texte_clause` pour confirmer qu'aucun « l'article X » n'est écrit en dur dans un texte. Si un en existe, le traiter via `correction_renvois`, l'outil déjà écrit dans `agents/document_generation_validation/tools/commun/correction_renvois.py` — mais il restera inactif tant que la correction 17 n'aura pas ajouté le pacte à `TOOLS_PAR_DOCUMENT`.

**Comment on vérifie** : la recherche ne renvoie aucun « article N » en dur dans les textes de clause.

---

## Correction 16 — Clôture, signatures, titre du document

**Ce qui est faux aujourd'hui** : le pacte saisit `lieu_signature_pacte`, `date_signature_pacte` et `nombre_exemplaires_pacte` à l'Article 10.10, mais **rien n'est généré pour signer**. Le document sort du parcours sans espace de signature : il n'est pas signable tel quel. C'est le pendant exact du point 2.5 des statuts (« le document doit être signable tel quel »).

Et le titre du document est calculé par `document_type.replace("_", " ").title()` (l. 2520 et 2577) → le PDF s'intitule **« Pacte Fondateurs »**.

**Correction proposée :**

**a. Bloc signature généré** — créer `backend/entrepreneur/services/pacte_fondateurs_resolvers.py` avec `_resoudre_signatures_associes` (port de `statuts_sas_resolvers.py` l. 332) : une ligne de signature par partie au pacte, alimentée par `identification_des_parties`. La section `nombre_exemplaires_signatures` reste l'endroit où sont saisis le lieu et la date.

**b. Titre du document** — l. 2520 et 2577 :

```python
# AVANT
titre_document = "Statuts" if document_type == DOCUMENT_TYPE_STATUTS else document_type.replace("_", " ").title()

# APRÈS
_TITRES_DOCUMENT = {DOCUMENT_TYPE_STATUTS: "Statuts", "pacte_fondateurs": "Pacte de fondateurs"}
titre_document = _TITRES_DOCUMENT.get(document_type, document_type.replace("_", " ").title())
```

**c. Formatage des saisies** — traité par la correction 13d, pas de travail supplémentaire.

**Les annexes** des statuts n'ont pas d'équivalent : le pacte n'en a pas. Rien à porter.

**Comment on vérifie** : le PDF s'intitule « Pacte de fondateurs » et se termine par une ligne de signature par partie, avec le lieu et la date saisis.

---

# Bloc 5 — Le filet final

## Correction 17 — La validation globale avant génération

**Ce qui est faux aujourd'hui** : `valider_session` renvoie `pret: true` en no-op pour le pacte — `TOOLS_PAR_DOCUMENT` ne contient que `"statuts"`. Donc un pacte avec quinze `(… non renseigné)` et des délais incohérents entre clauses se génère sans rien dire.

**Correction proposée** : brancher le pacte sur l'agent de validation déjà écrit.

1. `agents/document_generation_validation/document_generation_validation.py` — ajouter la clé `"pacte_fondateurs"` à `TOOLS_PAR_DOCUMENT`. **2 outils sont réutilisables tels quels** : `correction_renvois` et `filet_placeholders`, tous deux dans `tools/commun/` et sans accès base. Les 4 autres sont dans `tools/statuts/` et portent sur les apports et les dirigeants — sans objet ici. Il en faut écrire de nouveaux, portant sur la logique propre au pacte : cohérence entre clauses (une préemption exercée après son délai de caducité, une clause 7.4 dont les deux anniversaires sont incohérents), et revérification des champs « à vérifier ».

2. `tools/commun/controle_juridique_attente.py` — `_VERIFICATEURS` n'a que `{"statuts": check_statuts_section}`. Ajouter `pacte_fondateurs` : c'est le filet qui rattrape les champs notés « à vérifier » par la correction 10.

3. `backend/entrepreneur/services/document_generation_validation_service.py` — `_libelles_sections` (l. 55) réimporte `SECTIONS_HORS_ARTICLE` et `libelle_article` : adapter à la signature généralisée de la correction 13c.

4. **Écran** — `StatutsValidationFinaleStep.tsx` (214 lignes) → `components/documentGeneration/DocumentValidationFinaleStep.tsx`, paramétré par `document_type`. Les routes existent déjà (`validation-finale` l. 423, `sections/{code}/rouvrir` l. 441, `appliquer` l. 460, `annuler` l. 482), mais `rouvrir_section` / `appliquer_correction` / `annuler_correction` sont écrits pour le parcours des facultatifs statuts.

5. **Page** — ajouter la phase `validation-finale` à `PacteFondateursV2Page`.

**Point d'attention** : `rouvrir_section` (l. 775) supprime la réponse d'une section, les réponses calculées qui suivent, et les sections `depend_de_section` **en cascade**. Sur le pacte, l'Article 3 (`preemption_preference`) commande 1 section et l'Article 2 (`inalienabilite`) en commande 2. Ces deux cascades doivent être vérifiées avant livraison — c'est le seul endroit où une correction du pacte peut casser le service statuts.

**Comment on vérifie** : un pacte généré ne contient plus aucun `(… non renseigné)` ; un délai incohérent entre deux clauses est signalé avant la génération, avec « Corriger → » qui ramène à la bonne page.

---

# Décisions à trancher avant de commencer

Aucune de ces questions ne devrait être décidée en cours de route.

| # | Question | Pour quoi trancher |
|---|---|---|
| 1 | **`clause_liquidite` 7.4.2 / 7.4.3** : deux anniversaires distincts (ouverture d'un droit / date limite) sont confirmés. On les garde séparés et on supprime seulement le mot « rappel » du libellé ? | Correction 6 |
| 2 | **`9.5.1` / `9.5.2`** : un second niveau de numérotation, ou dérogation explicite pour ces deux titres ? | Correction 13 |
| 3 | **Signatures du pacte** : générées automatiquement comme pour les statuts, ou laissées vides ? Recommandation : générées. | Correction 16 |
| 4 | **`date_signature_pacte`** : saisie par l'utilisateur ou date du jour ? Aujourd'hui elle est saisie, et elle change à chaque génération. | Correction 16 |
| 5 | **Le préambule liste** tous les associés du projet, ou seulement les `est_partie_au_pacte_fondateurs` ? Aujourd'hui : les seconds. | Correction 8 |
| 6 | **Seuil de la pré-validation** : bloquant pour l'identité des parties (elle s'imprime dans l'en-tête), avertissement pour le reste ? Recommandation : oui. | Correction 8 |
| 7 | **Forme juridique** : le pacte s'applique-t-il à toutes les formes ? Aujourd'hui `formes_juridiques_concernees` est `null` partout — une forme exclue ne serait détectée qu'à la première section. | Correction 8 |
| 8 | **`duree` hors du contrôle « jamais négatif »** : ajouter `duree` au module générique — ce qui bénéficierait aussi aux statuts — ou déclarer 16 critères `min: 1` dans le clausier du pacte ? | Correction 9 |

---

# Fichiers

**Pacte — cœur du service**

```text
backend/shared/knowledge_base/scripts/data/pacte_fondateurs/decisions_articles.json   # 74 titres + 6 doublons
backend/shared/knowledge_base/scripts/pacte_fondateurs/generate_pacte_fondateurs_v2.py # garde-fous
backend/entrepreneur/scripts/data/pacte_fondateurs_*.json                             # sorties générées
backend/entrepreneur/scripts/seed_pacte_fondateurs_v2.py
backend/entrepreneur/services/document_generation_service.py     # autoskip, numérotation
backend/entrepreneur/services/document_generation_router.py      # niveaux A et B, prévalidation
backend/entrepreneur/services/pacte_fondateurs_prevalidation.py # NOUVEAU       (correction 8)
backend/entrepreneur/services/pacte_fondateurs_resolvers.py     # NOUVEAU       (correction 16)
agents/contract_agent/pacte_clause_guardrail_service.py          # NOUVEAU       (correction 10)
agents/config/prompts.yaml, agents/config/llm_config.yaml                          (correction 10)
frontend/src/entrepreneur/pages/PacteFondateursV2Page.tsx
frontend/src/entrepreneur/components/pacteFondateursV2/PacteSectionFormV2.tsx
frontend/src/entrepreneur/components/pacteFondateursV2/PactePrevalidationStep.tsx # NOUVEAU (correction 8)
frontend/src/entrepreneur/components/pacteFondateursV2/PacteReglesNotice.tsx      # NOUVEAU (correction 9)
```

**Partagé — à extraire, sans casser le service statuts**

```text
backend/entrepreneur/services/document_numerotation.py         # depuis statuts_sas_numerotation.py   (correction 13)
backend/entrepreneur/services/statuts_sas_regles_validite.py     # déjà agnostique : ne rien changer   (correction 9)
frontend/src/entrepreneur/components/documentGeneration/         # ChampAlerte, ReglesNotice,
                                                                 # DocumentValidationFinaleStep        (corrections 12, 17)
```
