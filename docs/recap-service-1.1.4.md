# Récap — Service 1.1.4, Générateur de statuts guidé (SAS uniquement, v1)

*Dernière mise à jour : 24/09/2026 (après-midi). Audit du clausier **terminé et
appliqué** ; refonte du parcours **terminée** (étapes 3 à 7, dont explications
générées + relues) ; 17 articles hors périmètre **exclus définitivement** ;
**lots 1 à 5 « données automatiques »** faits (plus aucune donnée du projet
redemandée dans les statuts). **Reste** : test réel complet (utilisateur),
pré-validation + validation globale, renumérotation des articles au rendu.
Détail des corrections du clausier : `audit-clausier-statuts-sas.md`.*

## Objectif du service

**Service 1.1.4 — Générateur de statuts guidé** (EPIC-01, Incrément 1).

> Génère les statuts de la société avec explication de l'impact de chaque
> clause. Saisie guidée de l'objet social, du capital, de la gouvernance.

User story : *en tant que fondateur, je veux comprendre l'impact des clauses
de mes statuts, pour ne pas signer un document que je ne comprends pas.*

## Ce que ce service recouvre

1. **Collecte de données** → 1.1.4 (ce document).
2. **Génération avec human-in-the-loop** → moteur du service **1.1.13**,
   réutilisé (`document_type="statuts"`).
3. **Explication** → par **article facultatif** (écran de choix, étapes 4-5) ;
   service 1.1.15 (clause par clause) pas étendu aux statuts.
4. **Vérification de validité** → garde-fou générique
   (`legal_clause_guardrail_service.py`).

## Décisions actées avec l'utilisateur

| Point | Décision |
|---|---|
| Portée juridique v1 | **SAS uniquement** — SARL en v2 |
| `document_type` | **`"statuts"`**, constante unique `DOCUMENT_TYPE_STATUTS` (`statuts_sas_renderer.py`) |
| Source du contenu | **Modèle Bpifrance Création** |
| Séparation pacte / statuts | Modules et renderers séparés (Template Method) |
| Numéros d'article des renvois | `article_cible` écrit par le générateur, lu au rendu |
| Parcours | Art. 1-7 → **écran de choix des facultatifs** → un seul parcours dans l'ordre légal |
| Sections sans saisie | Générées directement, jamais affichées (statuts uniquement) |
| Données automatiques manquantes | **Pas de contrôle pendant le parcours** : **pré-validation** au démarrage + **validation globale** avant génération — à construire |
| Variables auto-remplies | **Masquées dans le formulaire**, visibles dans l'aperçu PDF |
| **Règle « donnée du projet »** (24/09) | Toute donnée qui existe dans le projet (profil juridique, associés, dirigeants) est **saisie une seule fois dans son écran** (Informations légales / Équipe & capital / Dirigeants) et **jamais redemandée dans les statuts**. Garde-fou dans le générateur (`VARIABLES_DONNEES_PROJET`) |
| Articles hors périmètre | **17 articles exclus définitivement** du clausier (9, 10, 12, 13, 25, 26, 29, 31, 33-38, 42, 45, 46) |
| Explications des facultatifs | Générées par LLM (`article_explanation_service.py`), **relues par un humain** (fichier `.md` + commande `importer`) |

## Tables (base de données)

| Table | Rôle |
|---|---|
| `contract_clauses_library` | Clauses candidates + `variables_requises` (JSONB) |
| `clause_validity_criteria` | Critères de validité |
| `document_templates` | Squelette ordonné — pas de colonne `article` (déduit du dernier `titre_article_N`) |
| `project_associates` | Associés ; **`description_apport_nature` saisissable** (lot 2) |
| `project_legal_profiles` | Faits juridiques ; **objet social, durée, sigle, raison d'être, objectifs ESS, capital, nombre d'actions, valeur nominale, greffe, lieu et date de signature saisissables** (lot 1) |
| `company_officers` | Dirigeants — **saisissables** (lot 5) : Président, DG, membres du comité, mandataire |
| `article_explications` | Explications des articles facultatifs (migration `e7b2d4f6a8c1`, fusion des 2 têtes Alembic) |
| `document_generation_sessions` | Session + réponses (JSONB) ; clé réservée `__facultatifs_choisis__` |
| `document_generation_variable_values` | Valeur finale de chaque variable par version |

## Pipeline de production du contenu juridique

`decisions_articles_statuts_sas.json` (**source de vérité**, corrections
tracées dans `note`) → `generate_statuts_sas_v2.py` (lancé depuis `wink/`,
contrôles bloquants dont `VARIABLES_DONNEES_PROJET`) → JSON de sortie →
`seed_statuts_sas.py` (**purge automatique** des positions/clauses obsolètes).

État actuel : **88 clauses, 101 sections (+ identification des parties), 8
critères**. Variables encore saisies dans les statuts : **78** (vrais choix de
rédaction : délais, majorités, dépositaire, commissaire, annexes…).

## Catalogue des types de variable

- **Saisies** : `texte`, `nombre`, `montant`, `date`, `choix`,
  `texte_par_associe`, `nombre_par_associe` (apports en industrie, un champ
  par apporteur).
- **Automatiques** (masquées) : `auto_nom_societe`, `auto_profil_juridique`
  (dates au format JJ/MM/AAAA), `auto_siege_social`, `auto_montant_apports_*`,
  **`auto_apport_par_associe`** (lot 3 : sommes, actions, valeur nominale,
  désignation du bien par apporteur), `auto_nom_complet_associe`,
  `auto_adresse_associe`, `auto_officier_pm`, `auto_duree_fonctions_officier`,
  `auto_identite_associe` (vrai choix si plusieurs candidats).
- **Renvois** : `reference_croisee`.

## Architecture backend

### Moteur générique — `document_generation_service.py`

Pour les statuts, `_advance_to_next_section` applique dans l'ordre :
1. **Pause** sur l'écran des facultatifs à l'Art. 8 ;
2. **Exclusion** des sections d'un article facultatif non coché ;
3. `_applicable` (`depend_de_section`) ;
4. **Sections déduites des réponses** (`SECTIONS_DERIVEES`) ;
5. **Sections d'apport selon les types d'apport réels** (`reponse_selon_types_apport`, lot 4) ;
6. **Variante PP/PM des nominations selon le dirigeant désigné** (`reponse_selon_dirigeants`, lot 5) ;
7. **Auto-génération** des `mention_obligatoire` sans rien à saisir.

« Précédent » ne revient jamais sur une section déduite ou auto-générée.

### Module statuts — `statuts_sas_resolvers.py`

- Résolveurs : apports (numéraire, nature, industrie, dispense L225-8-1),
  dirigeants (PP/PM, 3 rôles + mandataire), sélection d'associé, renvois.
- Écran des facultatifs (`FACULTATIFS_STATUTS`, 11 choix).
- `SECTIONS_DERIVEES` (déduites des réponses), `_SECTIONS_SELON_TYPE_APPORT`
  (déduites des associés), `_NOMINATIONS_PAR_ROLE` (déduites des dirigeants).

| Situation | Effet dans le parcours |
|---|---|
| Aucun apporteur en numéraire | Libération + dépôt des fonds retirés |
| Aucun apporteur en nature | Désignation + évaluation des apports en nature retirées |
| Apporteur en nature | Désignation incluse **sans question** ; évaluation = vrai choix |
| Aucun apporteur en industrie | Section retirée |
| Président/DG/comité désigné | Variante « personne physique / morale » déduite, non posée |

### Services / routes ajoutés le 24/09

- `project_service._verifier_coherence_capital` : nombre d'actions × valeur
  nominale = capital (après fusion avec l'existant), erreur 400 sinon.
- **`services/company_officer_service.py`** (lot 5) : `list_officers`,
  `create_officer`, `update_officer`, `delete_officer` — une action = un
  enregistrement ; règles vérifiées sur l'état final (`_preparer`) : 1 seul
  Président / DG / mandataire, associé du bon projet, identité requise hors
  associé, identité d'un associé jamais dupliquée. Routes `GET/POST
  /projects/{id}/officers`, `PATCH/DELETE /projects/{id}/officers/{officer_id}`
  dans `project_router.py`.
- Schémas : `project_legal_profile_schemas` (+ capital, actions, valeur
  nominale, greffe), `project_associate_schemas` (+ `description_apport_nature`,
  vidée si l'apport n'est pas en nature), `company_officer_schemas`
  (+ `nom_complet`, rôle `mandataire`).
- Explications : `agents/contract_agent/article_explanation_service.py`,
  `article_explication_service.py`, script
  `generate_statuts_article_explanations.py` (`generer`, `exporter`,
  `valider`, **`importer`** = valide les textes corrigés dans le `.md`).

## Frontend

| Fichier | Rôle |
|---|---|
| `pages/StatutsSasPage.tsx` | Page ; écran des facultatifs quand `choix_facultatifs_requis` |
| `components/statutsSas/StatutsFacultatifsStep.tsx` | Écran de choix, « À quoi ça sert ? » (explications validées, sinon textes provisoires) |
| `components/statutsSas/StatutsSectionForm.tsx` | Formulaire ; variables auto masquées ; badge facultatif |
| **`components/StatutsRedactionFields.tsx`** (lot 1) | Bloc « Pour la rédaction des statuts » (11 champs), validation capital = actions × valeur avec corrections chiffrées proposées |
| `components/UpdateLegalProfileForm.tsx`, `pages/ProjectLegalInfoPage.tsx` | Utilisent ce bloc ; carte d'affichage au format français (20 000 €, 01/10/2026) |
| `pages/TeamCapitalPage.tsx` (lot 2) | Champ « Bien apporté », obligatoire si apport en nature |
| **`pages/DirigeantsPage.tsx`** (lot 5, route `/mon-projet/dirigeants`, entrée « Dirigeants » du menu) | Page à part, comme « Équipe & capital » (qui POSSÈDE vs qui DIRIGE) : un bloc par rôle, chaque action enregistrée immédiatement |
| **`components/dirigeants/`** : `officerRoles.ts` (référentiel des rôles), `OfficerRoleBlock.tsx` (bloc + « + Ajouter », bord orange si Président manquant), `OfficerRow.tsx` (ligne, Modifier, suppression confirmée dans la ligne), `OfficerFormModal.tsx` (ajout/modif d'UN dirigeant, « Qui ? » en 3 boutons) | UX validée par l'utilisateur le 24/09 |
| `api/projectApi.ts` | Types + `getOfficers`, `replaceOfficers` |

`tsc` : aucune erreur dans les fichiers du service (4 erreurs préexistantes
dans `ProjectPublicProfilePage.tsx` et `ResearcherProfileDetailsPage.tsx`,
hors périmètre).

## Mise en forme du document — lots C, A, B (24/09/2026, après relecture d'un PDF réel)

| Lot | Correction |
|---|---|
| **C** | La clôture était rattachée à l'Art. 44 (facultatif) et disparaissait (formulaire + PDF) s'il n'était pas coché. `SECTIONS_HORS_ARTICLE` (résolveurs) la sort de tout article ; le formulaire affiche « Clôture des statuts ». |
| **A** (clausier) | Titres d'article = intitulé seul ; sous-numéros en dur (6.1, 17.2…) remplacés par le marqueur **« § Titre »** ; instructions du modèle imprimées supprimées (Art. 6, 28) ; Art. 22 : clause « justes motifs » en double supprimée (le groupe de variantes passable porte l'option) ; Art. 7 : « intégralement/partiellement libérées » **déduit** de l'Art. 6 (`reference_croisee` + nouveau `valeur_par_defaut`) ; Art. 28 : délai de convocation en jours ; « 1o/2o » -> « 1°/2° » ; clôture : lieu/date **saisis** (décision utilisateur, ils changent à chaque génération), annexe I texte fixe, annexe II puces fixes, **annexe III seulement si l'Art. 44 est inclus** (`cloture_annexe_mandat`), annexe IV supprimée, **lignes de signature automatiques** (`auto_signatures_associes`). Garde-fou du générateur : refuse « N.N » et « Article N - » écrits en dur. |
| **B** (rendu) | Nouveau module **`services/statuts_sas_numerotation.py`** : numéros d'article **calculés au rendu** sur les articles présents (1…n sans trou), sous-titres « § » numérotés « n.k. » en gras (une seule fois pour les blocs répétés par apporteur), titres de clause plus imprimés (libellés du formulaire), renvois « article X » traduits en numéro affiché (« (article non inclus…) » sinon), en-tête du formulaire « Article n – Titre ». Aussi : un seul « Statuts » (pas de titre de document), plus de « Et/Ou », dates saisies en JJ/MM/AAAA, dirigeant non désigné -> « (Président non désigné — page Dirigeants) ». Pacte non modifié (tout est conditionné à `DOCUMENT_TYPE_STATUTS`). |

Dette : colonnes `lieu_signature_statuts`/`date_signature_statuts` sans usage ; paragraphes « 1. 2. » internes aux articles (Art. 17, 22, 28) gardés dans le texte car cités par des renvois « paragraphe N ».

## Pré-validation au démarrage (24/09/2026)

- **`services/statuts_sas_prevalidation.py`** : `prevalider_statuts(db, project_id, siege_formate)` -> liste de problèmes `{code, message, page}` (lecture seule). Contrôle : profil juridique (dénomination, **forme exactement « SAS »** — sinon toutes les sections seraient non applicables —, siège, objet, durée, capital, actions, valeur nominale, greffe, cohérence capital) ; associés (≥ 1, total 100 %, identité imprimée dans l'en-tête : PP adresse/naissance/situation matrimoniale, PM dénomination/forme/capital/siège/greffe/SIREN/représentant ; bien apporté si apport en nature) ; Président désigné.
- `document_generation_service.prevalider` + route `GET …/document-generation/{type}/prevalidation` (`PrevalidationRead`). Autres documents : toujours prêts.
- Frontend : `components/statutsSas/StatutsPrevalidationStep.tsx` (problèmes regroupés par page, bouton « Compléter → », « Vérifier à nouveau ») ; `StatutsSasPage` : phase `prevalidation` au clic « Commencer ».
- `TeamCapitalPage` : ajout du champ **situation et régime matrimonial** (imprimé dans l'en-tête, jusqu'ici non saisissable).
- Limite assumée : contrôle côté démarrage uniquement (pas de blocage backend sur chaque soumission) ; la validation globale avant génération sera le garde-fou serveur.

## Garde-fou niveau A — règles de validité vérifiées par code (24/09/2026, statuts uniquement)

- Constat (critique du garde-fou du pacte) : les critères chiffrés de `clause_validity_criteria` n'étaient donnés qu'au LLM, qui ne voit que les champs `texte` -> les limites sur les nombres n'étaient **jamais** appliquées (10 % de libération passait). Le garde-fou LLM tourne aussi sur les statuts avec un prompt « pacte » (à corriger au niveau B).
- **`services/statuts_sas_regles_validite.py`** (fonctions pures) : `verifier_regles(variables_requises, criteres, valeurs)` -> TOUS les problèmes `{variable, libelle, message, base_legale, gravite}`. Contrat `valeur_limite` : `variable`/`variables`, `min`, `max`, `min_exclu`, `max_exclu`, `somme_max_exclue`, `min_variable`, `gravite` (`bloquant` | `avertissement`). Règle intégrée : nombre/montant jamais négatif.
- Router : `_run_regles_validite` AVANT le garde-fou LLM (statuts uniquement) -> 422 `{message, problemes, avertissements_seulement}` ; `SectionAnswerSubmit.confirmer_avertissements` pour continuer malgré des avertissements.
- Clausier : critères rendus vérifiables — libération 50-100 % (bloquant), inaliénabilité 1-10 ans (bloquant, variable passée de `texte` à `nombre` + « ans » dans le texte), délais d'agrément (avertissement), + 4 nouveaux : majorité renforcée > 50 %, pourcentage de convocation 0-100 %, délai de silence ≥ délai de réponse (avertissement), nombre d'exemplaires ≥ 1. 12 critères au total. **Seed nécessaire.**
- Frontend : `components/statutsSas/StatutsReglesNotice.tsx` (liste rouge/orange, base légale, « Continuer quand même »).
- **Complément (24/09/2026)** : moteur étendu — **dates** (comparaisons entre dates, `min_jours`/`max_jours` par rapport à aujourd'hui), **`max_variable`**, **valeurs par associé** (chaque apporteur vérifié et nommé), **jour + mois** (`jour_variable`/`mois_variable`/`exclure`). **37 critères** dont **32 vérifiés par code** (délais ≥ 1 jour, comité ≥ 1 membre + avertissement si 1, membres convoquants ≤ membres du comité, premier dividende 0-100 %, montants > 0, chronologie commissaire, plausibilité des dates, % bénéfices/pertes des apporteurs en industrie, exercice : jour existant et pas le 1er janvier, 1re clôture future et ≤ 24 mois). 5 non vérifiables par code (déjà couverts ailleurs ou relevant du LLM / de la validation globale). Art. 30 : jour/mois d'ouverture saisis (nombre + choix), **fin d'exercice calculée** (`auto_fin_exercice`, `_resoudre_exercice_social`, « 1er juillet -> 30 juin »). 21 libellés vagues précisés. Contrôle de propriété du projet ajouté avant les règles. Tests : 32/32 critères (valeur hors borne bloquée, valeur correcte acceptée, gravité correcte), aucun faux positif sur saisie vide, aucune variable cible inexistante.
- ~~Reste (niveau B)~~ fait, voir ci-dessous : LLM ciblé (`controle_juridique`), prompt par document, un appel par section, cache, pas de blocage si panne.

## Garde-fou niveau B — contrôle juridique LLM ciblé (24/09/2026, statuts uniquement)

- Constat : l'ancien garde-fou (celui du pacte) jugeait **chaque** champ `texte` (adresse, nom…) avec un prompt « pacte d'associés », sans le texte de la clause, contre des critères déjà vérifiés par code -> faux positifs (adresse du dépositaire refusée) et un appel payant par champ.
- **Clausier** : 14 variables marquées `controle_juridique: true` (texte libre à portée juridique : exceptions inaliénabilité/préemption/agrément, motifs d'exclusion + majorité + prix de rachat, motifs de révocation du Président, décisions soumises à autorisation, opérations réservées / à majorité renforcée, avantages particuliers ×3, prestations en industrie par associé). Garde du générateur : `controle_juridique` réservé aux types texte.
- **`agents/contract_agent/statuts_clause_guardrail_service.py`** : `check_statuts_section(titre_clause, texte_clause, champs, autres_valeurs, criteres)` -> `{nom: ChampResultat}` ; **un appel par section**, cache mémoire (512 entrées, clé = empreinte du prompt), champ absent de la réponse = autorisé. Réutilise `_get_client`/`_create_completion_with_backoff` du garde-fou du pacte. Config `contract_agent.statuts_clause_guardrail` (gpt-oss-120b, température 0) + prompt SAS (ne juge pas style/incomplétude, doute -> autorise, liberté statutaire L. 227-1, article cité seulement si certain, reformulation du champ seul).
- `statuts_sas_regles_validite.critere_verifiable_par_code` : le LLM ne reçoit **que** les critères que le code ne vérifie pas.
- Router : pour les statuts, `_run_regles_validite` (A) puis `_run_guardrail_statuts` (B) ; le pacte garde `_run_guardrail_on_free_text`. Refus -> 422 au format `problemes` (bloquant, `reformulation_proposee` par champ). **LLM en panne -> saisie acceptée**, champs notés `controle_juridique_en_attente` dans la réponse de section (`submit_section(..., controle_juridique_en_attente=)`) -> à revérifier par la validation globale.
- Frontend : `StatutsReglesNotice` affiche la « Proposition conforme » + bouton « Copier ».
- Tests hors appli : parsing, filtrage champ inconnu, cache (1 seul appel pour 2 soumissions identiques), champ vide ignoré, panne -> exception, filtre des critères. tsc : aucune nouvelle erreur.
- Choix assumé : un refus LLM est **bloquant** (pas de « Continuer quand même »). Risque : faux positif sans échappatoire autre que reformuler ; le prompt est réglé pour autoriser en cas de doute. À revoir si des faux positifs apparaissent en test (passer en `avertissement`).

## Affichage des erreurs par champ (24/09/2026, retour utilisateur)

- Chaque problème (niveaux A et B) s'affiche **sous son champ** (sous la case de l'associé pour une saisie par associé) : bordure rouge/orange + une ligne courte + « Détails ▾ » (message complet, base légale, proposition conforme avec « Utiliser cette proposition »). Nouveau `components/statutsSas/StatutsChampAlerte.tsx`.
- Sous le bouton : un résumé d'une ligne (`StatutsReglesNotice`, « 2 champs à corriger ↑ » / « 1 point à vérifier · Continuer quand même ») ; défilement + focus sur le premier champ en faute à chaque réponse du serveur ; l'erreur d'un champ disparaît dès qu'il est modifié.
- Backend : chaque problème porte `message_court` et `associe_id` ; LLM : `motif_court`. Doublon supprimé : pas de règle « valeur négative » sur un champ qui a déjà un minimum.
- Générateur : erreur si un champ est à la fois ciblé par un critère vérifié par code et marqué `controle_juridique` (jamais de double contrôle A + LLM ; 0 cas aujourd'hui).
- Aucun changement de clausier : pas de seed.

## Validation globale avant génération (24/09/2026)

- **Agent `agents/document_generation_validation/`** (décision utilisateur : dossier propre sous `agents/`, tools, étapes séquentielles). `document_generation_validation.py` : `valider(document_type, contexte)` lance dans l'ordre les tools de `TOOLS_PAR_DOCUMENT[document_type]` (document absent = prêt), tous toujours (pas d'arrêt au premier problème) ; un tool en erreur devient un avertissement. Ordre fixe décidé par le code, pas par un LLM (résultat reproductible pour un contrôle bloquant).
- `contexte.py` (données, aucun accès base), `probleme.py` (`Probleme`, `Etape`), `outils.py`. Tools : `tools/statuts/` ① `dirigeants_selon_articles` (DG / comité avec effectif minimum / mandataire exigés par les articles inclus ; avertissement si dirigeant désigné sans article), ② `coherence_apports` (somme déposée = numéraire libéré ; surplus = souscrit − libéré), ③ `chronologie_dates` (dépôt, certificat, rapport/désignation du commissaire ≤ signature ; 1re clôture après), ④ `dispense_commissaire` (L. 227-1 al. 4 + D. 227-3 : aucun apport en nature > 30 000 €, total ≤ moitié du capital) ; `tools/commun/` ⑤ `controle_juridique_attente` (toujours lancé ; LLM seulement pour les champs `controle_juridique_en_attente` ; panne -> avertissement), ⑥ `filet_placeholders` (en dernier ; « (… non renseigné) », « non désigné », « (article non inclus…) » dans le document assemblé ; pas de doublon avec un problème déjà signalé sur la même cible).
- Chaque problème : `message_court`, `message`, `gravite`, cible `section` (rouvrir) ou `page` (informations_legales / equipe_capital / dirigeants), `base_legale`, `reformulation_proposee`.
- Backend : `services/document_generation_validation_service.py` construit le contexte (une lecture) et appelle l'agent ; route `GET …/{type}/validation-finale` -> `{pret, etapes, problemes}` ; `finalize_session` refuse (`ValidationFinaleError` -> 422 `{message, validation}`) tant qu'un problème bloquant reste. Garde-fou LLM : `construire_champs` / `construire_autres_valeurs` partagés entre la saisie (router) et le tool ⑤.
- **Correction ciblée** : `rouvrir_section` (route `POST …/sections/{code}/rouvrir`) retire seulement la réponse de la section, les réponses calculées qui suivent et les sections dépendantes (`depend_de_section` en cascade) ; garde tout le reste ; copie sous `__correction_en_cours__` (formulaire prérempli, même après rechargement). Parcours terminé -> clé retirée, retour automatique à la vérification. `annuler_correction` (`POST …/correction/annuler`) remet les réponses d'avant. « Section précédente » refusé pendant une correction. Titre de l'Art. 8 jamais retiré (sinon l'écran des facultatifs réapparaît).
- Frontend : `components/statutsSas/StatutsValidationFinaleStep.tsx` (étapes, problèmes bloquants puis avertissements, « Corriger → » / « Page → », « Détails ▾ », « Vérifier à nouveau », « Générer » actif seulement si prêt, « Générer quand même » si avertissements seuls) ; bandeau « ✏️ Correction depuis la vérification finale · ↩ Revenir à la vérification » dans `StatutsSectionForm` ; `StatutsSasPage` relance la vérification dès que le parcours est terminé ; `ValidationFinaleBloqueeError` si la génération est refusée.
- **Montants au format français** : `document_renderer_base.formater_montant` (« 20 000 », « 1 250,50 », espaces insécables) appliqué aux apports, valeur nominale, capital (profil, en-tête, dirigeants PM) et aux montants saisis (`_formater_montants_saisis`). `auto_profil_juridique` numérique aussi formaté (effet aussi sur le pacte s'il en utilise : amélioration, pas de régression attendue).
- Tests (hors appli, scripts hors dépôt faute de dossier `tests/` prévu par l'architecture) : noms de clauses/variables utilisés par les tools présents dans le clausier ; chaque tool (cas en faute et cas correct) ; LLM simulé (refus, panne, aucun appel sans champ en attente) ; tool en erreur ; `rouvrir_section` / `annuler_correction` / refus ; rendu PDF d'un montant. `tsc` : aucune nouvelle erreur. Pas de seed.
- Écarts / dette assumés : 5 tools sur 6 sans LLM rangés sous `agents/` (décision utilisateur) ; noms de variables du clausier écrits dans les tools (protégés par le test ci-dessus, à intégrer quand un dossier de tests existera) ; document assemblé deux fois à la génération (validation + rendu) ; comité : le Président est compté dans l'effectif (« dont le Président »).

## Vérification finale — cartes claires, renvois d'article (25/09/2026)

- **Cartes** : chaque problème porte `champ`, `valeur_actuelle`, `correction_proposee` (+ `message` sous « Pourquoi ? ») ; `valeur_a_appliquer` quand la correction est certaine (somme déposée, reste à libérer) -> bouton **« Appliquer »** (`POST …/validation-finale/appliquer`, `service.appliquer_correction` : section répondue par l'utilisateur, variable saisissable, règles niveau A respectées), puis revérification.
- **Dirigeants** : tool ① contrôle aussi la durée des fonctions du premier dirigeant de chaque rôle nommé ; pré-validation : durée du Président. Filet : sections de nomination / mandat -> page Dirigeants ; en-tête et apports -> Équipe & capital ; autres sections automatiques -> Informations légales ; section saisie -> « Corriger ».
- **Renvois d'article (notre problème, jamais montré à l'utilisateur ; décision du 25/09/2026, version finale)** : correction UNIQUEMENT à la vérification finale, rien pendant la rédaction, aucune clause ni article supprimé, aucun message. Chaque renvoi du clausier porte `si_article_absent` (`cible_obligatoire` | `texte` {remplace, par} | `liaison` | `aucune`) ; le générateur refuse un renvoi sans règle. Nouveau tool **`tools/commun/correction_renvois.py`**, lancé **en premier** : si l'article visé est absent et que la règle est `texte`, il ajoute une correction (remplacement exact, sans LLM) à `contexte.corrections_texte` ; sinon il laisse le texte. `finalize_session` applique ces corrections au PDF final seulement (`_assemble_document_blocks(..., corrections_texte)`). Le filet ne signale plus « (article non inclus…) ». Une seule phrase de remplacement aujourd'hui (domaine réservé sans Art. 4 -> « • toute modification statutaire. »). Conservé : la liaison `droit_preemption.ajout_demande_agrement` rendue vide (bug du numéro d'article imprimé seul). Retirés (non demandés) : adaptation pendant la rédaction, retrait de clause, dépendance « Changement de contrôle » -> « Exclusion », message « problème technique ».
- **Pas de seed** : seules les `variables_requises` de 13 clauses changent (texte inchangé -> embeddings valides). Script jetable `backend/entrepreneur/scripts/jetable_maj_variables_statuts.py` (aperçu puis `--ecrire`, refuse si un texte diffère), **à supprimer après exécution**.
- Limite : l'aperçu pendant la rédaction peut encore montrer « (article non inclus…) » ; seul le PDF final est corrigé (décision utilisateur). Les renvois `aucune` restent tels quels s'ils se produisent.

## Dette technique / points d'attention

- **Données automatiques manquantes** : pas de contrôle pendant le parcours
  (décision utilisateur) → « (… non renseigné) » dans le PDF tant que la
  pré-validation + validation globale n'existent pas. À couvrir : profil
  juridique (champs obligatoires de la carte), Président désigné, bien apporté
  de chaque apporteur en nature, DG/comité si l'article est coché.
- **Numérotation** : trous (articles exclus) et titres obsolètes
  (« 29.1 », « 38.1 », « ARTICLE 2 - . ») → renumérotation au rendu à faire
  (titres + `article_cible`).
- **PUT associés / dirigeants** : remplace tous les champs de chaque ligne —
  un futur écran qui n'enverrait pas un champ l'effacerait (utiliser le PATCH,
  ou `exclude_unset` côté service).
- **Apport en industrie** : question oui/non conservée (l'inclure d'office
  demanderait d'afficher les champs sans la question).
- **Ordre des membres du comité** : créés dans la même transaction → même
  `created_at` ; seul le « premier » est lu par les clauses (limite déjà
  connue : un seul membre lu).
- **Deux sources pour « qui dirige »** : `project_associates.est_dirigeant/
  fonction_dirigeant` (Équipe & capital, utilisé par e21 et la règle « ≥ 1
  dirigeant ») et `company_officers` (page Dirigeants, utilisé par les
  statuts) — non synchronisées, peuvent se contredire (ex. Alice Présidente
  d'un côté, Bob de l'autre). Correction proposée (source unique
  `company_officers`, `est_dirigeant` calculé) **refusée par l'utilisateur
  le 24/09/2026 — laissée en l'état**, dette connue.
- Retrait d'un facultatif après coup (Art. 16 ↔ agrément) ; barre de
  progression qui compte les sections auto-générées ; retries Groq copiés
  dans 6 fichiers.
- Prompt des explications : la consigne « ce qui se passe sans l'article »
  pousse le LLM à inventer des règles → à reformuler avant une régénération.

## Reste à faire

1. **Utilisateur** : seed (`python -m backend.entrepreneur.scripts.seed_statuts_sas`),
   compléter Informations légales + Équipe & capital + Dirigeants,
   « Recommencer » la session statuts, test complet.
2. ~~Validation globale~~ faite (voir ci-dessus) — reste à tester en réel.
3. Mise à jour de `audit-clausier-statuts-sas.md`.
4. SARL (v2) ; relecture professionnelle du clausier.