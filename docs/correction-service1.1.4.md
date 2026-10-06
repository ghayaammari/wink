# Corrections et ajouts — Service 1.1.4, Générateur de statuts guidé (SAS)

*Rédigé le 24/09/2026. Ce document liste ce qui a été corrigé ou ajouté dans le parcours de rédaction des statuts. Chaque correction suit le même plan : **problème détecté**, **pourquoi corriger**, **correction effectuée**. Le détail technique complet est dans `recap-service-1.1.4-statuts-sas.md`, les corrections du texte juridique dans `audit-clausier-statuts-sas.md`.*

Rappel du fonctionnement : le texte des statuts vient d'un **clausier** (`decisions_articles_statuts_sas.json`, la source de vérité). Un générateur le transforme en fichiers JSON, puis le **seed** charge ces fichiers en base. Le **moteur de session** (`document_generation_service.py`) fait avancer l'utilisateur section par section et assemble le PDF.

---

## 1. Remplissage automatique (autofill) et sections passées automatiquement (autoskip)

### 1.1 Les données du projet étaient redemandées dans les statuts

- **Problème détecté** : le formulaire des statuts redemandait des informations déjà connues du projet : objet social, sigle, capital, nombre d'actions, bien apporté, nature des biens… L'utilisateur pouvait saisir une valeur différente de celle du projet.
- **Pourquoi corriger** : une même donnée saisie à deux endroits finit par se contredire (capital 10 000 € dans le projet, 20 000 € dans les statuts). C'est aussi une double saisie inutile.
- **Correction effectuée** :
  - **Règle posée** : une donnée du projet est saisie **une seule fois, dans son écran** (Informations légales, Équipe & capital, Dirigeants), et **jamais redemandée** dans les statuts.
  - **22 variables du clausier retypées** en types automatiques (`auto_profil_juridique`, `auto_apport_par_associe`, `auto_siege_social`…). Leur valeur est lue en base au moment du rendu.
  - **Garde-fou dans le générateur** (`VARIABLES_DONNEES_PROJET`) : si une variable qui correspond à une donnée du projet est déclarée comme saisie libre, le générateur refuse le clausier. La règle ne peut pas être cassée sans que ça se voie.

### 1.2 Les écrans du projet n'avaient pas tous les champs nécessaires

- **Problème détecté** : une fois ces données retirées des statuts, certaines n'étaient saisissables nulle part (capital, nombre d'actions, valeur nominale, greffe, adresse du siège, bien apporté en nature, régime matrimonial, dirigeants).
- **Pourquoi corriger** : sans elles, le PDF affichait « (… non renseigné) ».
- **Correction effectuée** :
  - **Informations légales** : nouveau bloc « Pour la rédaction des statuts » (`StatutsRedactionFields.tsx`) avec objet social, durée, sigle, capital, nombre d'actions, valeur d'une action, ville du greffe, adresse du siège, raison d'être, ESS. Le backend vérifie que **nombre d'actions × valeur = capital** (`_verifier_coherence_capital`). En cas d'erreur, le frontend propose des corrections chiffrées.
  - **Équipe & capital** : champ « Bien apporté » (obligatoire si l'apport est en nature) et champ « Situation et régime matrimonial » (imprimé dans l'en-tête des statuts).
  - **Nouvelle page Dirigeants** (`DirigeantsPage.tsx` + `components/dirigeants/`) : Président, DG, comité, mandataire. Un bouton « Ajouter » par rôle, « Modifier » / « Supprimer » par ligne, chaque action enregistrée tout de suite. Le backend (`company_officer_service.py`) garantit un seul Président, un seul DG et un seul mandataire, et n'accepte qu'un associé du projet.

### 1.3 Les champs automatiques s'affichaient dans le formulaire

- **Problème détecté** : les variables remplies automatiquement apparaissaient en lecture seule dans le formulaire.
- **Pourquoi corriger** : elles surchargeaient la page et faisaient croire qu'il y avait quelque chose à faire.
- **Correction effectuée** : elles sont **masquées dans le formulaire** et restent visibles dans l'aperçu PDF à droite. Seul le choix d'un associé parmi plusieurs reste affiché, parce que c'est un vrai choix.

### 1.4 Des questions dont la réponse est déjà connue

- **Problème détecté** : le parcours posait des questions dont la réponse se déduit des données, par exemple « apport en nature ? » alors qu'aucun associé n'apporte en nature, ou « Président personne physique ou morale ? » alors que le Président est déjà désigné.
- **Pourquoi corriger** : une question inutile ralentit et peut créer une incohérence si l'utilisateur répond autrement que ses données.
- **Correction effectuée** (autoskip dans `_advance_to_next_section`) :
  - **Selon les types d'apport** (`reponse_selon_types_apport`) : sans apporteur en numéraire, la libération et le dépôt des fonds sont retirés. Sans apporteur en nature, la désignation et l'évaluation sont retirées. Sans apporteur en industrie, la section est retirée.
  - **Selon les dirigeants** (`reponse_selon_dirigeants`) : la variante « personne physique / personne morale » est déduite du dirigeant désigné.
  - **Sections déduites des réponses précédentes** (`SECTIONS_DERIVEES`) : par exemple, l'Art. 7 « actions intégralement / partiellement libérées » est déduit du choix fait à l'Art. 6.
  - **Sections sans rien à saisir** : générées directement, jamais affichées.
  - « Section précédente » ne ramène jamais sur une section déduite ou générée automatiquement.

### 1.5 Formats des valeurs automatiques

- **Problème détecté** : les dates sortaient au format technique (`2026-10-01`) et la fin d'exercice devait être saisie à la main.
- **Pourquoi corriger** : un document juridique doit être lisible, et une donnée calculable ne doit pas être saisie (risque d'erreur).
- **Correction effectuée** : dates au format **JJ/MM/AAAA**. **Fin d'exercice calculée** (`auto_fin_exercice`) à partir du jour et du mois d'ouverture : ouverture le « 1er juillet » donne une clôture au « 30 juin ». **Lignes de signature** générées pour chaque associé (`auto_signatures_associes`).

---

## 2. Numérotation correcte des articles (document et interface)

### 2.1 Numéros écrits en dur dans le texte

- **Problème détecté** : sur un PDF réel, on trouvait des trous (« Article 7 » puis « Article 11 »), des doublons (« 6.1 » imprimé deux fois) et des titres cassés (« ARTICLE 2 - . »).
- **Pourquoi corriger** : les numéros venaient du modèle Bpifrance, alors que les articles présents dépendent des choix de l'utilisateur (facultatifs cochés ou non). Des statuts mal numérotés ne sont pas présentables.
- **Correction effectuée** :
  - **Clausier** : plus aucun numéro écrit. Un sous-titre s'écrit « § Titre ». Le générateur refuse « 6.1 » ou « Article 3 - » écrits en dur.
  - **Nouveau module `statuts_sas_numerotation.py`** : numéros **calculés au rendu** à partir des articles réellement présents (1, 2, 3… sans trou). Les sous-titres sont numérotés « 6.1. », « 6.2. » en gras, une seule fois même pour un bloc répété par apporteur.

### 2.2 Renvois vers d'autres articles

- **Problème détecté** : « visé à l'article 22 » pointait vers le numéro du modèle, pas vers le numéro affiché.
- **Pourquoi corriger** : un renvoi faux rend la clause inapplicable ou trompeuse.
- **Correction effectuée** : le renvoi garde le numéro logique du clausier et il est traduit au rendu en numéro affiché. Si l'article cité n'est pas inclus, le texte le signale au lieu d'afficher un faux numéro.

### 2.3 Titres en double et titre du document

- **Problème détecté** : les titres de clause du formulaire (« Cessions libres »…) s'imprimaient dans le PDF sous le titre de l'article. Le document n'avait pas de titre, ou avait « Statuts » en double.
- **Pourquoi corriger** : ce sont des libellés de formulaire, pas des titres juridiques.
- **Correction effectuée** : seuls les titres d'article sont imprimés (« Article 3 – Dénomination sociale »). Le document a un seul titre « Statuts ».

### 2.4 Numéro d'article dans l'interface

- **Problème détecté** : l'en-tête du formulaire affichait l'ancien numéro, et « Article 44 » au-dessus de la clôture.
- **Pourquoi corriger** : l'utilisateur doit voir le même numéro dans le formulaire et dans le PDF.
- **Correction effectuée** : l'en-tête utilise la même numérotation que le PDF (« Article 12 – Président »). La clôture est sortie de tout article (`SECTIONS_HORS_ARTICLE`) et s'affiche « Clôture des statuts ». Avant, elle disparaissait si l'Art. 44 n'était pas coché.

### 2.5 Clôture et annexes

- **Problème détecté** : des instructions du modèle étaient imprimées, les annexes facultatives étaient mélangées aux obligatoires, et les signatures étaient à écrire à la main.
- **Pourquoi corriger** : le document doit être signable tel quel.
- **Correction effectuée** : lieu et date de signature **saisis** (décision utilisateur : ils changent à chaque génération). Annexes : seules les obligatoires sont gardées (I fixe, II en puces fixes, III seulement si l'Art. 44 est inclus, IV supprimée). Signatures générées automatiquement.

---

## 3. Pré-validation avant l'affichage des pages de saisie

- **Problème détecté** : on pouvait commencer la rédaction avec un projet incomplet (pas de capital, pas de Président, associés à 90 %…). Le PDF sortait alors avec des trous « (… non renseigné) », et l'utilisateur ne le découvrait qu'à la fin.
- **Pourquoi corriger** : ces données sont remplies automatiquement, donc elles ne sont jamais demandées pendant le parcours. Elles doivent être vérifiées **avant** de commencer.
- **Correction effectuée** :
  - **Nouveau `statuts_sas_prevalidation.py`** : au clic sur « Commencer », il vérifie :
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

- **Problème détecté** : le garde-fou existant (celui du pacte) jugeait **chaque** champ texte, adresse ou nom compris, avec un prompt qui parlait de « pacte d'associés » et sans le texte de la clause. Il a par exemple refusé l'adresse du dépositaire en la jugeant contre « somme > 0 ». En plus, il faisait un appel payant par champ.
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

## Reste à faire

- **Validation globale avant génération** : règles entre sections (somme déposée = numéraire libéré, date de dépôt ≤ date de signature, dispense de commissaire…), revérification des champs notés « à vérifier » par le garde-fou, filet « aucun (… non renseigné) dans le PDF », montants au format français (« 20 000 » au lieu de « 20000.00 »).
- Décisions en attente : inclure tous les associés dans l'en-tête (pas seulement les fondateurs) ; « Président » avec une majuscule à l'Art. 15.