# Corrections et ajouts — Service 1.1.4, Générateur de statuts guidé (SAS)

---

## 1. Remplissage automatique (autofill) et sections passées automatiquement (autoskip)

### 1.1 Les données du projet étaient redemandées dans les statuts

- **Problème détecté** : le formulaire redemandait des informations déjà connues du projet : objet social, sigle, capital, nombre d'actions, bien apporté, nature des biens… L'utilisateur pouvait saisir une valeur différente de celle du projet.
- **Correction effectuée** :
  - **En cas ou des variables sont auto rempli en ne les affiches pas dans le formulaire**
  - **Et pour les clauses obligatoire dans tous ces variable sont autorempli en n'affiche pas la page en fait skip automatique a l'ecran suivant** .

### 1.2 Les écrans du projet n'avaient pas tous les champs nécessaires

### 1.3 Les champs automatiques s'affichaient dans le formulaire

- **Problème détecté** : les variables remplies automatiquement apparaissaient en lecture seule dans le formulaire.
- **Pourquoi corriger** : elles surchargeaient la page et faisaient croire qu'il y avait quelque chose à faire.
- **Correction effectuée** : elles sont **masquées dans le formulaire** et restent visibles dans l'aperçu PDF à droite. Seul le choix d'un associé parmi plusieurs reste affiché, parce que c'est un vrai choix.

### 1.4 Des questions dont la réponse est déjà connue

- **Problème détecté** : le parcours posait des questions dont la réponse se déduit des données, par exemple du profil  
- **Correction effectuée** (autoskip dans `_advance_to_next_section`) :

---

## 2. Numérotation correcte des articles (document et interface)

### 2.1 Numéros écrits en dur dans le texte

- **Problème détecté** : sur un PDF réel, on trouvait des trous (« Article 7 » puis « Article 11 »), des doublons (« 6.1 » imprimé deux fois) et des titres cassés (« ARTICLE 2 - . »).
- **Pourquoi corriger** : les numéros venaient du modèle Bpifrance, alors que les articles présents ou clauses  dépendent des choix de l'utilisateur (facultatifs cochés ou non). Des statuts mal numérotés ne sont pas présentables.
- **Correction effectuée** :
  - **Clausier** : plus aucun numéro écrit. Un sous-titre s'écrit « § Titre ». Le générateur refuse « 6.1 » ou « Article 3 - » écrits en dur.
  - **Nouveau module** `statuts_sas_numerotation.py` : numéros **calculés au rendu** à partir des articles réellement présents (1, 2, 3… sans trou). Les sous-titres sont numérotés « 6.1. », « 6.2. » en gras, une seule fois même pour un bloc répété par apporteur.


- Si l'article cité n'est pas inclus, le texte le signale au lieu d'afficher un faux numéro..

---

## 3. Pré-validation avant l'affichage des pages de saisie

- **Problème détecté** : on pouvait commencer la rédaction avec un projet incomplet (pas de capital, pas de Président, associés à 90 %…). Le PDF sortait alors avec des trous « (… non renseigné) », et l'utilisateur ne le découvrait qu'à la fin.
- **Pourquoi corriger** : ces données sont remplies automatiquement, donc elles ne sont jamais demandées pendant le parcours. Elles doivent être vérifiées **avant** de commencer.
- **Correction effectuée** :
  - **Nouveau** `statuts_sas_prevalidation.py` : au clic sur « Commencer », il vérifie :
    - le profil juridique : dénomination, **forme exactement « SAS »** (sinon toutes les sections seraient écartées et les statuts vides), siège, objet, durée, capital, actions, valeur, greffe, cohérence du capital ;
    - les associés : au moins un, **total 100 %**, identité complète imprimée dans l'en-tête, bien apporté si l'apport est en nature ;
    - un **Président désigné**.
  - Route `GET …/prevalidation`. Écran `StatutsPrevalidationStep.tsx` : problèmes regroupés par page, bouton « Compléter → » vers la bonne page, puis « Vérifier à nouveau ».
  - Règle de maintenance : tout champ lu automatiquement par les statuts doit être contrôlé ici.

---

## 4. Validation des champs saisis : règles par code et garde-fou juridique

### 4.1 Les limites chiffrées n'étaient jamais vérifiées

- **Problème détecté** : les critères de validité (libération ≥ 50 %, inaliénabilité ≤ 10 ans…) n'étaient donnés qu'au LLM, qui ne regardait que les champs texte. Une libération à **10 %** passait sans alerte.
- **Pourquoi corriger** : c'était une irrégularité légale non détectée. Une limite chiffrée se vérifie par du code : gratuit, instantané, toujours le même résultat.
- **Correction effectuée** (niveau A, `statuts_sas_regles_validite.py`) :
  - Règles vérifiées par code, **avant** tout appel au LLM : bornes min/max, comparaison entre deux champs (délai de silence ≥ délai de réponse), dates (pas dans le passé, pas plus de 24 mois pour la 1re clôture), somme de plusieurs champs, jour + mois existant (pas de « 31 février »), valeurs par associé, jamais de nombre négatif.
  - **37 critères** dans le clausier, dont **32 vérifiés par code**, tous testés (valeur hors borne refusée, valeur correcte acceptée).
  - Deux niveaux de gravité : **bloquant** (on doit corriger) et **avertissement** (« Continuer quand même »).
  - Tous les problèmes sont renvoyés en une fois, pas seulement le premier.
  - Libellés vagues précisés (21 champs), et exercice social revu (jour d'ouverture saisi, fin calculée).

### 4.2 Le garde-fou LLM refusait des saisies correctes

- **Problème détecté** : le garde-fou existant (celui du pacte) jugeait **chaque** champ texte, adresse ou nom compris, avec un prompt qui parlait de « pacte d'associés » et sans le texte de la clause. Il a par exemple refusé l'adresse du dépositaire en la jugeant contre « somme &gt; 0 ». En plus, il faisait un appel payant par champ.
- **Pourquoi corriger** : un faux positif bloque l'utilisateur sans raison. Juger un champ sans sa clause n'a pas de sens.
- **Correction effectuée** (niveau B, `statuts_clause_guardrail_service.py`) :
  - **Ciblé** : seuls **14 champs** marqués `controle_juridique` dans le clausier passent par le LLM. Ce sont des textes libres à portée juridique : exceptions à l'agrément ou à la préemption, motifs d'exclusion, motifs de révocation, avantages particuliers, prestations en industrie…
  - **Contexte complet** : texte de la clause, libellé du champ, autres valeurs de la section, et prompt propre aux statuts de SAS. Il ne juge ni le style ni l'orthographe. En cas de doute, il autorise.
  - **Un seul appel par section**, avec un cache : renvoyer la même saisie ne coûte rien.
  - **LLM en panne : pas de blocage.** La saisie est acceptée et les champs sont notés « à vérifier » pour la validation globale.
  - Le pacte garde son garde-fou actuel, non modifié.

### 4.3 Pas de double contrôle

- **Problème détecté** : risque qu'un même champ soit jugé à la fois par le code et par le LLM, avec deux verdicts qui peuvent se contredire.
- **Pourquoi corriger** : un seul contrôle par champ, le plus fiable.
- **Correction effectuée** : le LLM ne reçoit jamais un critère déjà vérifié par code (`critere_verifiable_par_code`). Le générateur refuse un champ qui serait à la fois ciblé par un critère et marqué `controle_juridique`. Il n'y a aucun cas aujourd'hui.

### 4.4 Affichage des erreurs

- **Problème détecté** : toutes les erreurs étaient empilées dans un gros bloc sous le bouton, loin des champs concernés. Certaines apparaissaient en double (« -12 : ne peut pas être négatif » + « -12 : doit être au moins 1 jour »).
- **Pourquoi corriger** : l'utilisateur doit voir tout de suite **quel champ** corriger et **comment**, sans lire un pavé.
- **Correction effectuée** :
  - Chaque erreur est affichée **sous son champ**, sous la case de l'associé concerné pour une saisie par associé : bordure rouge (bloquant) ou orange (avertissement), puis **une ligne courte** (« Minimum : 1 jour »).
  - **« Détails ▾ »** affiche le message complet, la base légale et, pour le LLM, une **proposition conforme** avec le bouton « Utiliser cette proposition », qui remplit le champ (`StatutsChampAlerte.tsx`).
  - Sous le bouton, il ne reste qu'**une ligne de résumé** : « 2 champs à corriger ↑ » (le clic ramène au premier champ), ou « 1 point à vérifier · Continuer quand même ».
  - La page défile jusqu'au premier champ en faute et y place le curseur. L'erreur d'un champ **disparaît dès qu'on le modifie**.
  - Doublon supprimé : pas de règle « valeur négative » sur un champ qui a déjà un minimum.

---

## 5. Corrections d'affichage du formulaire

### 5.1 Description répétée sous l'option choisie

- **Problème détecté** : après le choix d'une option (ex. Art. 4 « Transfert exclusif par décision des associés »), sa description était répétée dans un encadré juste en dessous. C'était aussi le cas quand l'option ouvrait des champs à remplir (ex. Art. 6 « Actions partiellement libérées »).
- **Pourquoi corriger** : c'est une redondance, la description est déjà dans la carte sélectionnée.
- **Correction effectuée** : l'encadré est supprimé. On passe directement aux champs à remplir quand il y en a. L'explication générale de la section, en haut, est conservée.

### 5.2 Note « complétée automatiquement » trompeuse

- **Problème détecté** : après un choix de l'utilisateur, une clause sans champ affichait « Rien à renseigner ici : cette clause est complétée automatiquement ».
- **Pourquoi corriger** : c'est faux, c'est l'utilisateur qui a fait le choix, la clause n'est pas automatique.
- **Correction effectuée** : la note n'est plus affichée que pour les clauses **obligatoires** sans aucune saisie, où elle est vraie.

### 5.3 Double clic pour une clause optionnelle sans champ

- **Problème détecté** : pour une clause optionnelle sans rien à remplir (ex. Art. 15 « Dividende majoré »), il fallait cliquer « Oui, inclure », lire une note, puis cliquer « Valider ».
- **Pourquoi corriger** : le second clic n'apporte rien et ralentit le parcours.
- **Correction effectuée** : « Oui, inclure cette clause » enregistre et **passe directement à la section suivante**. « Valider » ne réapparaît que si l'enregistrement échoue, au retour sur la section, ou pour un article facultatif déjà coché (pas de bouton « Oui » dans ce cas).

---