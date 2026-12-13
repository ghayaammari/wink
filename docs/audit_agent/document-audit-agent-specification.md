# Spécification — `document_audit_agent`

**Statut : en construction, section par section, chaque section verrouillée avec l'utilisateur avant la suivante.** Ce document remplace, à terme, les 15 fichiers dispersés sous `docs/analyse-explication-document/` (voir `claude/spec-agent-audit-completude-coherence-pacte-statuts.md` pour l'analyse qui a motivé cette reprise à zéro — contradictions trouvées entre `00`→`07`, notamment collision d'ID `C-13`, statut Bpifrance contradictoire, plan de fichiers `01 §7.1` jamais aligné avec le code réel).

**Plan complet (confirmé le 2026-09-28, Section 4 renommée le 2026-09-28)** : 1. Objectif et périmètre — 1-P. Proposition — 2. Entrées et socle de découpage — 3. Mécanisme d'extraction PDF — 4. Liste des tools — 5. Format de sortie — 6. Plan de tests et critères de non-régression — 7. Hors périmètre explicite.

**Sections verrouillées : 7/7** (+ la section "1 - Proposition", verrouillée séparément — Section 6 traitée par décision de report plutôt que par contenu rédigé). Section 2 vérifiée et corrigée contre le code réel le 2026-09-28. Section 3 verrouillée intégralement (3.1-3.5) le 2026-09-28, vérifiée contre le code réel. Section 4 renommée "Liste des tools" et scindée en 3 sous-catégories — **4.A entièrement rempli (INT, OBS, LEG — 2026-09-29 ; INT-3 `contradictions_clauses.py` ajouté le 2026-10-03)**, table de correspondance `project_legal_profiles` entièrement vérifiée, collision d'ID `C-13` investiguée et résolue, conception LEG passée d'un mappage déterministe pré-construit à une vérification LLM par lots d'articles (asynchrone, avec cache), 4.B recadré le 2026-10-03 (justification déterministe seulement, pas un hub LLM générique), **4.C renommé "Orchestrateur" et entièrement rempli le 2026-10-03** (déjà construit pour l'essentiel — `document_audit_agent.py`/`rapport.py` — delta identifié : sync/async, 1-P.2, bug pacte). **Section 5 entièrement remplie le 2026-10-03** (schéma `document_audits`/`document_audit_anomalies` avec 3 colonnes à ajouter, organisation du rapport par famille). **Section 6 reportée après implémentation (décision du 2026-10-04)** — tests écrits tool par tool, pas en amont. **Section 7 entièrement remplie le 2026-10-04** (6 points, dont `risques_clauses.py` — nouveau gap signalé par l'utilisateur, spécifié intégralement en Section 7 comme perspective, **non rattaché à INT/OBS/LEG** et non implémenté en v1 — correction : une première version l'avait rattaché à LEG dans 4.A, déplacée ici sur demande explicite de l'utilisateur).

---

## 1. Objectif et périmètre — VERROUILLÉ

Reconstruite à partir du cahier des charges Notion (échange utilisateur ↔ opencode, source de vérité la plus récente et la plus détaillée), en descopant les éléments non nécessaires à une v1 buildable maintenant.

### 1.1 Nom et positionnement

**`document_audit_agent`** — agent nouveau et distinct de `ContractAgent` (l'agent d'explication).

Séparation justifiée par des contraintes de code réelles : `ContractAgent` ne lit jamais `document_generation_sessions`, travaille sur le template (pas l'instance figée), produit du texte libre en 1 appel, sortie non structurée. L'audit a besoin de l'inverse : lecture de l'instance figée, codes techniques exposés, 20-60 appels LLM potentiels, sortie structurée avec statut d'avancement.

> **Note ouverte (non bloquante) :** le nom `document_audit_agent` est en discussion — voir échange du 2026-09-28 sur la précision du terme "audit" (générique, ne distingue pas cohérence vs complétude légale, ne signale pas le caractère purement informatif/non bloquant). Alternatives proposées : `document_coherence_agent`, `post_generation_audit_agent`. Aucune décision prise — à trancher avant l'implémentation du nom de dossier `agents/`.

### 1.2 Besoin réel

Après génération d'un pacte de fondateurs ou de statuts SAS par Wink, l'utilisateur n'a aucun moyen de savoir si :
- le document est **cohérent avec lui-même** (une valeur figée au moment X contredit une autre valeur du même document) ;
- le document est **encore cohérent avec le profil actuel du projet** (le projet a évolué depuis la génération, le document non) ;
- le document est **juridiquement complet** (une mention obligatoire manque, le greffe refusera le dépôt).

L'agent audit répond à ces trois questions sur un document déjà généré. Il ne génère rien, ne rédige rien depuis zéro — il **contrôle**.

### 1.3 Les 3 familles de détection

| Famille | Question posée | Référence utilisée |
|---|---|---|
| **INT** — incohérence interne | Le document se contredit-il lui-même ? | Le document seul |
| **OBS** — obsolescence | Le document figé correspond-il encore au profil vivant du projet ? | Valeurs figées (`document_generation_variable_values`) comparées au profil vivant : `project_legal_profiles`, `project_associates`, `company_officers` (ce dernier **statuts uniquement**, voir Section 2) |
| **LEG** — complétude légale | Une mention imposée par la loi ou le greffe manque-t-elle ? | `obligations_documentaire` (nouvelle table, à construire — **non peuplée en v1**, voir 1-P.4). **Concerne uniquement les statuts SAS** — le pacte de fondateurs n'a, par nature, aucune obligation légale de contenu (voir Q1-bis résolue en 1.10) |

La complétude structurelle (le document respecte-t-il son propre gabarit `obligatoire`) n'est **pas** une famille de détection utilisateur — c'est un contrôle qualité interne du générateur, jamais affiché dans le rapport d'audit. Voir 1-P.4 pour le raisonnement complet, et 1-P.6 pour le critère généralisé qui en découle.

### 1.4 Ce que l'agent explique, et ce qu'il n'explique pas

L'agent **n'explique pas le contenu du document** article par article — c'est le rôle de l'agent d'explication (`ContractAgent`).

Il **doit** en revanche expliquer, via le LLM, **pourquoi** une anomalie est détectée : pourquoi telle clause est jugée à risque, pourquoi deux clauses sont jugées incohérentes entre elles. Ce n'est pas une explication de contenu, c'est la justification du diagnostic — porté par le champ `message`/`consequence` d'une anomalie `source:'llm'`.

### 1.5 Les 5 garde-fous non négociables

1. **Ne jamais conclure "complet"** — uniquement une énumération vérifiable ("14 mentions vérifiées, 13 présentes, 1 absente : [...]"). *Pourquoi : le coût d'un faux silence (dépôt refusé) dépasse largement le coût d'une fausse alerte (2 minutes de vérification).*
2. **Le périmètre du contrôle est affiché en haut du rapport**, en une ligne factuelle. *Pourquoi : un avertissement lu détermine la confiance accordée au rapport ; un avertissement non lu ne sert à rien.*
3. **`source` (code|llm) et `confiance` visibles par défaut** sur chaque anomalie, jamais repliés dans un détail caché. *Pourquoi : une anomalie de source LLM sans base légale claire n'a pas le même poids qu'une anomalie déterministe.*
4. **Bouton "Signaler une erreur" sur chaque anomalie.** *Pourquoi : sans juriste en interne, c'est le seul mécanisme de correction du cache de risques/règles de résolution — transforme une contrainte en avantage (corpus de correction réel + métrique de dérive).*
5. **Le texte des clauses vient toujours du PDF réellement généré (extraction), jamais reconstruit depuis les résolveurs.** *Pourquoi : `_assemble_document_blocks` lit des tables vivantes — reconstruire produirait un texte différent de ce qui est dans le PDF, et ferait disparaître l'écart PDF-figé vs profil-vivant que l'audit doit détecter.*

### 1.6 Entrée et modèle d'exécution

**Entrée** : `document_version_id` (document déjà généré et figé, pas une session en cours).

**Exécution mixte, verrouillée le 2026-09-29** : les 7 contrôles déterministes (INT/OBS) restent synchrones — rien ne change, zéro latence LLM sur ce chemin. **LEG introduit le premier contrôle LLM (`completude_obligations.py`, voir 4.A) et passe donc en asynchrone** (job + polling, ou équivalent) : plusieurs appels LLM par lot d'articles (4.A) ne peuvent pas tenir dans le budget d'une requête HTTP synchrone sans risquer un timeout. *Pourquoi ce n'est pas une régression de la décision initiale : elle anticipait déjà ce moment ("à réintroduire seulement quand des contrôles LLM seront effectivement ajoutés") — LEG est ce moment.* Le rapport final agrège les deux : les anomalies INT/OBS sont disponibles immédiatement, les anomalies LEG arrivent après coup (ou le rapport attend la fin des deux, à trancher en Section 5 — hors périmètre de cette décision).

Déclenchement : bouton manuel dans l'interface, pas automatique après génération.

### 1.7 Effet du rapport

**Purement informatif.** L'audit ne modifie jamais le document, ne rouvre jamais la session de génération, ne déclenche aucune régénération.

Seule action disponible sur une anomalie : **"Voir la proposition"** — affichage côte à côte de la valeur actuelle et de la correction suggérée, sans navigation, sans écriture en base.

Le flux "Aller corriger" (écriture dans la session + régénération, 2 nouveaux endpoints) est **hors périmètre v1**. *Pourquoi : `document_generation_service.py` bloque déjà toute correction post-génération par design (`SessionAlreadyCompleteError`) ; rouvrir ce blocage est un chantier à part entière.*

### 1.8 Sortie

Rapport stocké dans **2 tables persistées** :
- `document_audits` — l'en-tête du rapport, avec un `perimetre` (énumération vérifiable de ce qui a été contrôlé), **jamais un `verdict`**.
- `document_audit_anomalies` — une ligne par anomalie détectée.

**Affichage** : dans l'interface, avec un bouton "télécharger en PDF".

**Hors périmètre explicitement** : lien de partage signé et journal d'accès RGPD associé. *Pourquoi : pas de surface de partage externe → le rapport reste derrière l'authentification normale de l'app.*

### 1.9 Champs d'une anomalie

Au-delà du format `Probleme` déjà utilisé par `document_generation_validation` : `consequence` (affiché seulement si `source != 'llm'` OU `base_legale` renseignée — sinon "conséquence probable") ; `qui_intervient` ; `regle_de_resolution` (sourcée depuis le cache `regles_resolution`) ; `confiance` + `incertitude` (visibles par défaut) ; `source` (code|llm|les_deux) ; `statut` (nouvelle/corrigee/signalee_fausse) ; `trouve_dans_pdf: bool` pour les blocs — si un titre attendu n'est pas localisé, c'est une anomalie en soi, jamais un skip silencieux.

**Ajout acté le 2026-09-29** : `famille` (`INT`/`OBS`/`LEG`) — absent du code réel aujourd'hui (`anomalie.py` n'a que `code_controle`, pas de champ famille explicite), à ajouter. Voir 4.A pour le détail et la justification.

Le champ `effort` (estimation de temps de correction) est explicitement exclu.

### 1.10 Périmètre v1

- Les deux types de documents : pacte de fondateurs ET statuts SAS.
- Uniquement le **Mode M1** (document généré par Wink). Le Mode M2 (document uploadé) est hors périmètre v1 — dernière priorité, phase 7.
- Ordre de construction/test : **construction et test se font ensemble, document par document — statuts d'abord (construction + tests), pacte ensuite (construction + tests)**, jamais les deux en parallèle ni "construire les deux puis tester les deux". *Pourquoi statuts d'abord : le pacte est le cas facile (titres de clause présents dans le PDF), les statuts sont le cas dur (titres de clause supprimés par `numeroter_blocs`, seul l'article reste localisable). Commencer par le facile validerait faussement toute l'approche — erreur déjà commise dans une tentative précédente. Pourquoi construction+test ensemble et pas en deux phases séparées : un mécanisme d'extraction non testé au fur et à mesure peut sembler fonctionner en apparence sur les premiers documents alors qu'il échoue silencieusement sur des cas limites — tester au fil de la construction, pas après coup sur l'ensemble, est ce qui permet de détecter ça tôt.*

**Q1-bis — RÉSOLUE** (question : le pacte de fondateurs a-t-il de vraies obligations légales de contenu, ou est-il à 100% librement négociable par contrat privé ?)

**Réponse : 100% librement négociable, aucune obligation légale de contenu.** Confirmé par 3 sources concordantes :
- [Bpifrance Création](https://bpifrance-creation.fr/encyclopedie/structures-juridiques/entreprendre-a-plusieurs/pacte-dassocies-organisation) : "Le pacte d'associés n'est encadré par aucun texte spécifique mais est soumis au droit commun des contrats." Seule quasi-exigence identifiée (jurisprudence, pas la loi) : fixer une durée au pacte.
- [LegalStart](https://www.legalstart.fr/fiches-pratiques/sas/pacte-actionnaires-sas/) : le pacte n'est même pas obligatoire en soi ; son contenu est entièrement flexible, contrairement aux statuts qui doivent être déposés au greffe.
- [Avocats Picovschi](https://www.avocats-picovschi.com/pacte-d-associes-pacte-d-actionnaires-definition-clauses-limites-et-sanctions_article_2039.html) : "Le pacte d'associés n'a pas de contenu légalement imposé [...] aucune publicité légale ni [...] mentions obligatoires fixées par la loi." Régi par la liberté contractuelle, limité seulement par (1) les conditions générales de validité d'un contrat, (2) l'ordre public sociétaire (ex : art. 1844 Code civil, droit de vote), (3) l'articulation avec les statuts pour certains mécanismes réservés à ceux-ci.

**Conséquence sur la spec** : la famille LEG ne pourra **jamais** avoir de contrôle actif pour le pacte — pas seulement en v1, structurellement, faute de référentiel légal à construire. `obligations_documentaire` restera vide pour `pacte_fondateurs` ; LEG ne concerne que les **statuts**, où le Code de commerce impose un contenu réel. Reporté en 1.3.

---

## 1 - Proposition — VERROUILLÉE (non fusionnée avec la Section 1 par choix explicite)

### 1-P.1 Critères de succès mesurables

- **0 bloc mal localisé silencieusement** — tout titre attendu non trouvé dans le PDF produit une anomalie explicite (`trouve_dans_pdf: false`), jamais un skip muet.
- **0 conclusion "complet"** — chaque rapport affiche une énumération avec au moins 1 ligne "vérifié" par famille de contrôle active dans le `perimetre`.
- **Reproductibilité** — même `document_version_id` audité deux fois de suite sans changement du profil vivant → même liste d'anomalies, même ordre.
- **Isolation des pannes** — un contrôle qui lève une exception n'empêche pas les autres de s'exécuter, et apparaît comme une anomalie "contrôle non exécuté" plutôt que de disparaître silencieusement.
- **Jeu de documents de test minimal** — statuts simple, statuts avec section facultative non remplie, pacte à 3 associés, un document où une valeur ressemble à un titre.

*Pourquoi : sans ça, la Section 1 décrit un comportement voulu, pas une définition de "fini" vérifiable objectivement.*

### 1-P.2 Comportement en cas d'échec d'extraction partielle

**Si un bloc n'est pas localisé dans le PDF (`trouve_dans_pdf: false`), tout contrôle qui en dépend est marqué "non exécuté" pour ce bloc — jamais exécuté avec une valeur par défaut ou vide.**

*Pourquoi : sans cette règle, un contrôle pourrait traiter "bloc absent" comme "rien à signaler", recréant le faux-silence que le garde-fou 1 interdit — côté extraction plutôt que côté verdict.*

> **Écart constaté (2026-09-29, à corriger, voir 4.C)** : vérifié dans le code réel, aucun des 7 tools de détection actuels ne lit `trouve_dans_pdf`/`titre_absent`/`titre_duplique`/`ordre_incoherent`. Cette règle n'est donc pas encore implémentée — un bloc non localisé est aujourd'hui silencieusement absent des contrôles plutôt que marqué "non exécuté". Classé comme responsabilité de l'orchestrateur (4.C), pas d'un tool de détection individuel — voir 4.A.

### 1-P.3 Idempotence / re-déclenchement

**Chaque clic sur "auditer" crée un nouveau rapport (nouvelle ligne `document_audits`), l'historique reste consultable** — aucun rapport n'est écrasé.

*Pourquoi maintenant : impacte directement le schéma de `document_audits` (liste horodatée vs rapport unique). Le trancher après coup = migration.*

### 1-P.4 Périmètre réel de la famille LEG en v1 — et sort de la complétude structurelle

La complétude structurelle (le document respecte-t-il son propre gabarit `obligatoire`) **n'est pas un contrôle utilisateur.** C'est un contrôle qualité du générateur : si ce contrôle échoue, c'est Wink qui a mal assemblé le document, pas l'utilisateur qui a fait une erreur de saisie. L'exposer dans le rapport d'audit serait du self-judgment déguisé en défaut utilisateur, et l'utilisateur n'aurait de toute façon aucune action possible dessus (`regle_de_resolution` n'a pas de sens sur un bug d'assemblage).

Décision : ce contrôle est **calculé dès maintenant** (gratuit — zéro collecte, `document_templates.obligatoire` existe déjà) mais **routé uniquement en interne** (log/alerte équipe), jamais dans `document_audit_anomalies` ni dans le rapport affiché à l'utilisateur. Décidé interne dès le départ — pas "affiché puis caché plus tard", pour éviter qu'un retrait futur ne soit perçu comme "on cache un problème".

**Conséquence directe** : en v1, **la famille LEG n'a aucun contrôle actif côté utilisateur.** La table `obligations_documentaire` n'existe pas encore, et la complétude structurelle — le seul contrôle immédiatement réalisable — reste interne. Le `perimetre` du rapport v1 ne doit afficher que INT et OBS comme familles réellement vérifiées ; LEG doit être absent du rapport v1, ou affiché explicitement comme "non actif — en construction", jamais comme une famille couverte au même titre que les autres. **Et même une fois active, LEG ne concernera jamais le pacte de fondateurs (Q1-bis résolue en 1.10) — uniquement les statuts.**

*Pourquoi crucial : c'est le seul endroit où le garde-fou 1 pourrait être violé involontairement — pas par un rapport individuel, mais par la promesse implicite du nom "LEG" affiché dans le périmètre sans rien derrière.*

### 1-P.5 Registre du rapport

**Le rapport s'adresse à l'utilisateur du document (l'entrepreneur), pas à un juriste.** Ça cadre le niveau de langage attendu dans `message`/`consequence` — vulgarisé, pas du jargon de contrôle de conformité.

*Pourquoi : influence directement le prompt LLM pour la rédaction de ces champs ; rien ne le fixait jusqu'ici.*

### 1-P.6 Critère de routage interne vs utilisateur — VERROUILLÉ (2026-09-29)

Généralise le raisonnement de 1-P.4 (qui ne traitait que la complétude structurelle) à tout futur contrôle : **un contrôle reste interne (jamais dans `document_audit_anomalies`) uniquement quand conclure à une anomalie exige un jugement légal/interprétatif que le code ne peut pas garantir correct** — ex : la complétude structurelle, où le gabarit liste 29 mentions possibles alors que seules certaines sont réellement obligatoires selon les choix faits par l'utilisateur ; le code ne peut pas trancher ça avec certitude.

**Un contrôle reste côté utilisateur, même si sa cause est un bug de génération, quand le fait détecté est vérifiable avec certitude, sans interprétation** — ex : un renvoi qui pointe vers un article inexistant dans le document imprimé (`correction_renvois`, voir 4.A) : soit l'article existe, soit non, aucune ambiguïté légale.

*Pourquoi maintenant : sans ce critère écrit, chaque nouveau tool relance le même débat au cas par cas — déjà arrivé en décortiquant 4.A pour le placeholder non résolu et le renvoi cassé. Le trancher une fois, par écrit, évite de le rouvrir à chaque ajout.*

Cette règle **n'est jamais évaluée par le code au runtime** — c'est un critère de conception, appliqué une fois par nous à l'écriture de chaque tool, qui fixe ensuite définitivement sa destination (`document_audit_anomalies` ou log interne). Le code exécuté ne "juge" jamais rien : il exécute la destination déjà décidée, de façon strictement déterministe.

---

## 2. Entrées et socle de découpage — VERROUILLÉ ET VÉRIFIÉ CONTRE LE CODE (2026-09-28)

| Point | Décision |
|---|---|
| **Entrée** | `document_version_id` — la version finalisée à auditer (jamais un brouillon en cours) |
| **Données lues** (lecture seule, jamais d'écriture) | 1. le gabarit (`document_templates`) ; 2. les valeurs figées de cette version — `document_generation_variable_values`, **confirmé write-once en code** (seule écriture : `document_generation_service.py` l.2623, un INSERT à la finalisation ; jamais mis à jour ensuite) ; 3. le profil **vivant** du projet, lu depuis 3 tables précises : `project_legal_profiles`, `project_associates`, `company_officers` |
| **`company_officers` — cas particulier** | Utilisée **uniquement pour les statuts** (`statuts_sas_resolvers.py`, `statuts_sas_prevalidation.py`). Le pacte de fondateurs ne l'importe nulle part — logique métier : le pacte régit les associés entre eux, pas le mandat de dirigeant (art. 39-41, 44 du Code de commerce, propre aux statuts). **Conséquence pour la Section 4** : tout contrôle OBS portant sur les dirigeants n'existera que pour les statuts |
| **Mécanisme de découpage** | Recherche séquentielle par position de texte, ancres tirées des signets PDF — détail complet en **Section 3** |
| **Unité d'extraction** | Asymétrique (déjà décidé, `00`/D-005) : **article** pour les statuts, **clause** pour le pacte |
| **Document figé vs profil vivant** | Une divergence entre les deux (ex: siège social changé depuis la génération) n'est **pas une incohérence de rédaction** — le document a été correct au moment de sa génération, c'est le projet qui a changé depuis. Qualifiée à part : catégorie **"document obsolète" (OBS)** |

> **Note d'implémentation découverte en vérifiant le code (2026-09-28) :** un service backend `entrepreneur/services/document_audit_context_service.py` **existe déjà** (216 lignes) et construit précisément le `ContexteAudit` décrit dans ce tableau : il appelle `depuis_instance()` de l'agent, lit le profil vivant via les 3 tables ci-dessus, lit `obligations_documentaire` (vide, et le code le dit explicitement — cohérent avec le garde-fou 1), et lit les clauses retenues depuis `contract_clause_library`. L'implémentation de l'intégration backend est donc plus avancée qu'on ne le pensait — à prendre en compte quand on comparera la spec verrouillée au code réel (voir `claude/progression-agent-audit.md`).

---

## 3. Mécanisme d'extraction PDF — VERROUILLÉ (2026-09-28, vérifié contre le code réel)

### 3.1 Pourquoi extraire du PDF plutôt que faire confiance à la base

Le générateur de documents écrit en base les valeurs et clauses qu'il *pense* avoir utilisées. Un audit qui se contente de relire cette même base ne vérifie rien de nouveau — il répète l'affirmation du système qu'il est censé contrôler. Seul le PDF livré au client fait foi de ce qui a été *réellement* produit : c'est le seul artefact que l'utilisateur reçoit, et le seul qui ne peut pas être faussé par un bug interne à la génération (mapping erroné, clause manquante silencieusement, template cassé).

Toute donnée comparée par les contrôles doit provenir du texte extrait du PDF ou du profil vivant en base — jamais de :
- `document_generation_variable_values` : valeurs figées à la finalisation, write-once (voir Section 2) — décrit ce que le générateur affirme avoir utilisé, pas ce qui est réellement imprimé ;
- `document_generation_sessions` (`reponses`, `section_courante`) : trace mutable du processus de rédaction (variante de clause choisie, valeurs en brouillon par section) — reflète l'intention du générateur, pas le résultat livré. Vérifié dans le code (`document_generation_session.py`) : `reponses` est un JSONB modifiable (`onupdate=func.now()`), rempli au fil de la session, pas un instantané du rendu final.

**Chaîne de production du texte réellement imprimé, vérifiée dans le code** — aucune des tables ci-dessus ne contient ce texte tel quel : `contract_clauses_library.texte_clause` (template avec variables) → `document_generation_sessions.reponses` (référence de variante choisie + valeurs) → assemblage par `document_generation_service._clause_payload` (injection des valeurs dans le template) → `render_document_as_pdf` (rendu final). Le texte imprimé n'existe donc nulle part en base avant cette dernière étape — un bug à n'importe quel maillon de cette chaîne resterait invisible pour un audit qui ne lirait que la base.

### 3.2 Unité d'extraction

Confirmé dans `document_templates` (colonne `article_reference`) : l'asymétrie décidée en Section 2 correspond à une vraie différence de structure côté génération, pas à un choix arbitraire.

- **Pacte** : chaque `code_section` = une clause = un bloc de texte autonome dans le PDF. L'unité d'extraction est la clause.
- **Statuts** : plusieurs `code_section` peuvent partager le même `article_reference` et sont imprimées regroupées sous un seul numéro d'article — l'unité d'extraction est l'article, pas la section, car extraire au niveau `code_section` fragmenterait un article légal en morceaux sans sens juridique isolément.

### 3.3 Mécanisme de recherche séquentielle par position de texte

**Vérifié directement dans le code réel** (`agents/shared/document_processing/document_instance/bloc_splitter.py`) — mécanisme différent de ce qui avait été supposé initialement, et qui corrige une décision actée à tort dans la progression ("jamais les signets PDF").

**Les ancres viennent des signets PDF, pas d'une liste construite à l'avance depuis `document_templates`.** Raison mesurée et documentée dans le code lui-même : le gabarit statuts liste 29 ancres possibles, un document réel n'en imprime que 16 — l'utilisateur décoche des articles facultatifs à la rédaction, le rendu retire les articles non retenus et **recalcule la numérotation**. Le nombre et l'ordre des ancres réellement présentes ne sont donc pas prévisibles à l'avance depuis le gabarit seul ; les signets PDF, générés par le même rendu, donnent directement la liste réelle, déjà numérotée et dans l'ordre.

**Ceci ne contredit pas 3.1** : le signet ne fournit qu'un libellé et un ordre à chercher — jamais une position de confiance. La position réelle de chaque bloc est ensuite retrouvée par recherche dans le texte extrait, selon 4 règles non négociables (vérifiées dans le code) :

1. **Recherche strictement séquentielle** — chaque recherche commence après la position où s'est arrêtée la précédente, jamais une recherche libre sur tout le texte. *Pourquoi : un titre cité dans le corps d'une autre clause ("conformément à la clause X ci-dessus") décalerait sinon tout le découpage qui suit.*
2. **Un libellé introuvable est déclaré en anomalie, jamais cherché ailleurs, et le curseur n'avance pas.** *Pourquoi : une recherche globale avec repli attribuerait silencieusement le texte d'un article au suivant — un décalage silencieux est pire qu'un bloc absent, il produit un rapport faux avec une confiance à 100%.*
3. **Un libellé vide ou sans caractère alphanumérique est une erreur, pas une position valide.** *Pourquoi : `""` ou `"–"` matcherait la position 0 ou le premier tiret du document, et tout le découpage partirait de là sans lever d'erreur.*
4. **L'ordre des positions trouvées est vérifié** — une position inférieure ou égale à la précédente signale un problème de découpage, jamais un contenu à ignorer silencieusement.

**Déduplication des ancres** : un même libellé peut être imprimé deux fois avec un rendu légèrement différent (ex. "Article 1 -" et "Article 1 –", deux sections du gabarit portant le même titre). Seule la première occurrence sert d'ancre ; les suivantes sont comptées et signalées comme anomalie `titre_duplique` (défaut de rendu, pas un document illisible) — sans cette déduplication, la seconde occurrence serait cherchée après la première et jamais trouvée, provoquant un faux signalement sur un document parfaitement sain.

**Bloc préambule** : le texte avant la première ancre localisée (dénomination, forme juridique, date, lieu) est conservé comme bloc `preambule` — nécessaire pour les contrôles de cohérence identité/profil.

*Correction reportée dans la progression* : la décision actée "Découpage : recherche séquentielle par position de texte, jamais les signets PDF" était fausse telle quelle — remplacée par "les signets PDF fournissent la liste ordonnée des libellés à chercher, la position réelle reste toujours déterminée par recherche séquentielle dans le texte, jamais par la page indiquée dans le signet."

### 3.4 Cas limites

Supprime l'ancienne 3.4 ("table de correspondance des libellés PDF ↔ base") : rendue inutile par 3.3 — les signets donnent déjà le libellé et l'ordre, aucune table de correspondance à construire depuis la base.

Cas documentés directement dans le code réel (`bloc_splitter.py`, `valeurs_document.py`), repris tels quels plutôt qu'inventés :

| Cas | Comportement | Pourquoi |
|---|---|---|
| **Libellé du signet introuvable dans le texte** (`titre_absent`) | Anomalie déclarée, le curseur n'avance pas (règle 2 de 3.3) | Une recherche de repli attribuerait silencieusement le texte au bloc suivant — faux rapport à confiance 100% |
| **Ancre vide ou sans caractère alphanumérique** | Erreur levée (`AncreInvalideError`), pas juste une anomalie — bloque l'extraction entière pour ce document | `""` ou `"–"` matcherait la position 0 ou le premier tiret, décalant tout le découpage sans jamais lever d'alerte |
| **Position trouvée ≤ position précédente** (`ordre_incoherent`) | Anomalie déclarée | Signale un problème de découpage, jamais un contenu à ignorer |
| **Même libellé imprimé plusieurs fois** (ex. "Article 1 -" et "Article 1 –", deux tirets différents) | Une seule ancre retenue (la première), les suivantes comptées et signalées `titre_duplique` — défaut de rendu, pas document illisible | Sans dédup, la 2ᵉ occurrence serait cherchée après la 1ʳᵉ et jamais trouvée → faux signalement sur un document sain |
| **Aucun signet du tout dans le PDF** | Le document entier traité comme un seul bloc | Rien à découper, mais pas une erreur bloquante — les contrôles qui dépendent du découpage seront simplement marqués non exécutés (1-P.2) |
| **Signets présents mais aucun localisable dans le texte** | Idem — document entier en un seul bloc | Cas différent du précédent (signets existent mais ne matchent rien), même traitement défensif |
| **Texte avant la première ancre** | Conservé comme bloc `preambule` | Contient dénomination, forme juridique, date, lieu — nécessaire aux contrôles identité/profil |
| **Section de clôture sans ancre propre** (lieu/date de signature, nombre d'exemplaires) | Rattachée au dernier bloc localisé, pas orpheline | Sans cette règle, ces valeurs ne seraient rattachées à aucun bloc et resteraient invisibles à tout contrôle |
| **Deux sections du gabarit partagent le même titre affiché** (ex. préambule avec/sans investisseurs) | Bloc marqué ambigu, non rattaché par ressemblance — tranché seulement si l'instantané figé (`document_generation_variable_values`) ne contient qu'une des deux variantes | Jamais deviner : si les deux variantes ont des valeurs figées, le bloc reste non rattaché plutôt que d'être assigné au hasard |

### 3.5 Ce qui est produit en sortie

Vérifié dans le code (`bloc.py` + `hierarchie_builder.py`) — l'extraction produit une liste ordonnée d'objets `BlocAudit`, construite en deux passes distinctes.

**Passe 1 — `bloc_splitter` (PDF seul, 3.3)** : pour chaque bloc, `ordre`, `libelle` (tel qu'imprimé), `type_bloc` (déduit du libellé : article/clause/section/préambule), `titre`, `texte` (titre + corps, exactement ce que lit l'entrepreneur — jamais une reconstruction), `page_debut`, `trouve_dans_pdf`, et l'`anomalie` éventuelle (3.4). À ce stade, le bloc ne sait pas encore à quelle section du gabarit il correspond — cette info n'existe pas dans le PDF.

**Passe 2 — `hierarchie_builder` (croisement avec le gabarit)** : remplit `code_section`, `code_clause`, `article_reference`, `ordre_gabarit`, `numero_affiche`. Point de conception vérifié dans le code, qui renforce 3.1 : cette passe **ne rejoue jamais le moteur de génération** pour retrouver l'identité d'un bloc — option écartée et mesurée fausse (le rejeu donnait 15 articles, le PDF réel en contient 16, parce que `document_generation_sessions.reponses` a été modifiée après la génération sur un document réel du corpus). Le rapprochement se fait **par le titre**, pas par le numéro affiché : le numéro est un rang qui se décale dès qu'un article est décoché ailleurs, le titre reste unique parmi les ancres.

3 règles de rapprochement, dans l'esprit de 3.3/3.4 (jamais deviner) :
1. Titre qui correspond à **exactement un** candidat du gabarit → attribué.
2. Titre qui correspond à **plusieurs** candidats → jamais deviné, bloc marqué ambigu, reste non cliquable (`cliquable` = `code_section is not None or code_clause is not None`).
3. Titre sans aucun candidat → orphelin, signalé (gabarit modifié depuis la génération, ou rendu spécifique).

**Contrat produit pour la Section 4** : la liste ordonnée de `BlocAudit` (sérialisable via `to_dict()`), plus — via `PontValeurs` (`valeurs_document.py`) — la jointure vers les valeurs figées de chaque bloc. C'est cette structure, pas le PDF brut ni la base seule, que consomment les tools de détection de la Section 4.

---

## 4. Liste des tools — RENOMMÉE ET RESTRUCTURÉE (2026-09-28), 4.A ENTIÈREMENT REMPLI (2026-09-29)

Renommée depuis "Liste des contrôles" : le dossier `agents/document_audit_agent/` contient trois catégories de tools de responsabilité différente, pas seulement des contrôles de détection. Les regrouper sous un seul nom "contrôles" aurait été trompeur pour qui cherche plus tard "où sont les tools de génération du rapport."

### 4.A — Tools de détection (INT/OBS/LEG)

#### Champ `famille` — décision actée (2026-09-29)

`Anomalie` (`anomalie.py`) n'a aujourd'hui **aucun champ portant la famille INT/OBS/LEG**. La seule traçabilité existante est `code_controle` (l'identifiant du tool, `C-01`..`C-12`) — la famille d'une anomalie n'est donc déductible qu'en connaissant par cœur quel tool l'a produite, jamais lisible dans la donnée elle-même. Conséquence directe : le `perimetre` du rapport (garde-fou 2) ne peut pas aujourd'hui s'appuyer sur une donnée fiable pour dire "X anomalies INT, Y anomalies OBS".

**Décision** : ajouter un champ `famille` (`INT`/`OBS`/`LEG`) à `Anomalie`, renseigné explicitement à la construction de chaque anomalie — y compris dans les fichiers qui mélangent aujourd'hui plusieurs familles (pas de réorganisation de fichiers requise pour ça, voir ci-dessous).

#### Scission physique des fichiers mélangés — dette technique documentée, non prioritaire

`coherence_capital.py`, `coherence_identite.py` et `coherence_associes.py` mélangent aujourd'hui plusieurs familles dans le même fichier (détail par tool ci-dessous), ce qui viole la règle projet "un fichier, une responsabilité claire". Option étudiée : scinder chacun en un tool par famille, en partageant une **fonction commune de chargement des données** (valeurs figées + profil vivant) entre les tools issus d'un même fichier — sans ce partage, chaque tool séparé referait sa propre requête pour charger les mêmes données, doublon classique de type N+1.

**Décision (2026-09-29)** : cette scission générale n'est pas nécessaire pour que le rapport fonctionne correctement — l'ajout du champ `famille` seul résout le vrai besoin (distinguer les familles dans la donnée). Reste **non prioritaire, non planifiée** pour `coherence_associes.py` (mélange OBS/INT-1, arithmétique de répartition). **Exception actée pour `coherence_capital.py`/`coherence_identite.py`** : voir "Fusion des comparaisons OBS `project_legal_profiles`" ci-dessous — un cas particulier où la partie OBS migre réellement, pas seulement un champ ajouté.

#### Fusion des comparaisons OBS `project_legal_profiles` — décision actée (2026-09-29), table de correspondance vérifiée (2026-09-29)

**Constat de l'utilisateur** : pourquoi une comparaison OBS dédiée pour le capital (`coherence_capital.py`) plutôt qu'un seul tool générique pour tous les champs `project_legal_profiles` imprimés automatiquement dans le document ?

**Vérifié dans le code, deux découvertes qui confirment l'idée :**

1. **Le générateur fait déjà ça.** `document_generation_service.py` résout **9 champs distincts** de `ProjectLegalProfile` (`capital_social`, `valeur_nominale`, `nombre_actions`, `lieu_immatriculation`, `numero_siren`, `objet_social`, `duree_societe`, `sigle`, `raison_d_etre`) via un **seul type de variable générique**, `auto_profil_juridique`, piloté par un champ `champ` nommé dans le gabarit (`getattr(legal_profile, champ, None)`) — pas une fonction dédiée par champ. Seuls 3 champs sortent de ce mécanisme parce qu'ils ont vraiment besoin d'un traitement distinct : `legal_name` (`auto_nom_societe`), `legal_form` (`auto_forme_juridique`, table de synonymes), `registered_address` (`auto_siege_social`, JSONB→texte).
2. **L'infrastructure de comparaison typée existe déjà côté audit, mais `coherence_capital.py` ne l'utilise pas.** `agents/document_audit_agent/compareurs.py` fournit des comparateurs partagés — `comparer_texte`, `comparer_forme_juridique`, `comparer_adresse`, `comparer_chiffres`, `comparer_nombre` — que `coherence_identite.py` importe et utilise. **`coherence_capital.py` n'importe rien de ce module** : il réimplémente sa propre lecture de Decimal et sa propre tolérance (`_TOLERANCE = Decimal("0.01")`), séparément de `comparer_nombre` qui existe déjà dans `compareurs.py`. C'est une duplication réelle, pas seulement un choix d'organisation — deux implémentations de "comparer un nombre" qui peuvent diverger silencieusement.

**Décision** : la comparaison OBS de `capital_divergent` migre de `coherence_capital.py` vers le tool générique porté aujourd'hui par `coherence_identite.py`, en réutilisant `comparer_nombre` de `compareurs.py`. `coherence_capital.py` garde uniquement ses 3 checks INT-1 (recherche existentielle du montant imprimé) — son périmètre redevient réellement single-responsibility.

**Ce que "générique" ne veut pas dire** : pas une seule fonction d'égalité appliquée à tous les champs. Le tool reste piloté par une liste déclarative (champ → variable(s) figée(s) → comparateur), avec un comparateur différent selon le type de donnée — exactement le même principe que `auto_profil_juridique` côté génération, pas une simplification excessive qui casserait `legal_form`/`registered_address`.

**Les 3 points laissés ouverts précédemment — tranchés et vérifiés dans le code le 2026-09-29 :**

1. **Tolérance `0,01` sur les montants** — **gardée, généralisée, pas retirée.** Vérifié dans `agents/document_audit_agent/tests/test_coherence_capital.py` (`test_un_ecart_d_infime_nest_pas_une_anomalie`) : le test documente explicitement que "un centime d'écart vient de l'arrondi de lecture [extraction PDF], pas d'un changement". Ce n'est donc pas une tolérance métier optionnelle — c'est un garde-fou contre le bruit de l'extraction (arrondi Decimal), qui existe pour une vraie raison mesurée, pas par prudence non justifiée. `coherence_associes.py` a la même constante (`TOLERANCE = Decimal("0.01")`, ligne 81) pour la somme des pourcentages de répartition — confirme que c'est un principe déjà établi dans le codebase, pas une exception locale à `coherence_capital.py`. **Décision : ajouter un paramètre optionnel `tolerance: Decimal = Decimal("0")` à `comparer_nombre` dans `compareurs.py`**, appelé avec `Decimal("0.01")` pour tout champ Decimal monétaire extrait du texte (`capital_social`, `valeur_nominale` — tous deux `Numeric` en base, vérifié dans `project_legal_profile.py`), et sans argument (tolérance stricte, comportement actuel inchangé) pour tout champ qui n'est pas un montant (ex. un décompte entier).
2. **Format imprimé de `duree_societe`** — **vérifié, et correction d'une erreur de la table précédente.** Le texte du gabarit statuts est `"La durée de la Société est de (duree_societe) ans à compter de..."` — `"ans"` fait partie du texte fixe du gabarit, la valeur extraite à la position `(duree_societe)` est un nombre brut (colonne `Integer`, vérifié dans `project_legal_profile.py`), jamais une chaîne avec unité. **`comparer_nombre` est donc le bon comparateur, pas `extraire_duree`/`comparer_texte`.** Erreur trouvée en vérifiant : `duree_societe` **n'est pas imprimé dans le pacte du tout** — la seule variable `"duree"` du pacte (préambule exclu, vérifié : aucune occurrence de `duree`/`duree_societe` dans le préambule) sert à la clause d'inaliénabilité (durée pendant laquelle un associé ne peut céder ses titres), une durée **négociée par les parties**, sans lien avec `ProjectLegalProfile.duree_societe`. La table précédente confondait les deux à tort. `duree_societe` est donc **statuts-only**, comme `sigle`/`raison_d_etre`/`objectifs_ess`.
3. **`lieu_immatriculation` (`rcs`)** — **confirmé `comparer_texte`, pas `comparer_chiffres`.** Vérifié dans le gabarit statuts : `"immatriculée au Registre du commerce et des sociétés de (rcs) sous le no (numero_siren)"` — `(rcs)` est un nom de ville (ex. "Paris"), le numéro (SIREN) est une variable strictement séparée, déjà couverte par `comparer_chiffres`. Pas d'ambiguïté possible.

**Table de correspondance `project_legal_profiles` — attribut, variable figée, comparateur (vérifiée intégralement le 2026-09-29) :**

| Attribut (colonne) | Variable — statuts | Variable — pacte | Comparateur (`compareurs.py`) |
|---|---|---|---|
| `legal_name` | `denomination_sociale` | `denomination_sociale` | `comparer_texte` |
| `registered_address` (JSONB) | `siege_social` | `siege_social` | `comparer_adresse` |
| `legal_form` | `type_societe` | `type_societe` | `comparer_forme_juridique` |
| `siren` | `numero_siren` | `numero_siren` | `comparer_chiffres` |
| `capital_social` | `capital_social` (repli `total_capital`) | `capital` | `comparer_nombre(tolerance=Decimal("0.01"))` |
| `objet_social` | `activites_societe` | `activites_societe` | `comparer_texte` |
| `duree_societe` | `duree_societe` | **non imprimé** (le seul `duree` du pacte est la clause d'inaliénabilité négociée — sans lien avec `ProjectLegalProfile.duree_societe`, confusion corrigée le 2026-09-29) | `comparer_nombre` (tolérance stricte — entier, pas de bruit d'arrondi possible) |
| `sigle` | `sigle` | non imprimé | `comparer_texte` |
| `raison_d_etre` | `raison_d_etre` | non imprimé | `comparer_texte` |
| `objectifs_ess` | `objectifs_ess` | non imprimé | `comparer_texte` |
| `lieu_immatriculation` | `rcs` | non imprimé | `comparer_texte` |
| `valeur_nominale` | `valeur_nominale` (répété par associé) | `valeur_nominale` | `comparer_nombre(tolerance=Decimal("0.01"))` |
| `nombre_actions` | `nombre_actions` (Article 6, occurrence totale — voir correction ci-dessous) | `nombre_actions` (préambule) | `comparer_nombre` (tolérance stricte — entier) |

*Champs vérifiés non imprimés dans les templates actuels (rien à comparer)* : `date_signature_statuts`, `lieu_signature_statuts`, `siret`, `registration_number`, `naf_code`, `registration_date`, `vat_number`.

**Correction sur `nombre_actions` (2026-09-29, trouvée en vérifiant la collision d'ID `C-13`, voir ci-dessous)** : une première vérification avait classé `nombre_actions` entièrement hors périmètre, en confondant ses occurrences. En réalité `nombre_actions` est imprimé **5 fois** dans le gabarit statuts : 4 fois par associé (type `auto_apport_par_associe`, calculé — `pourcentage_capital × capital ÷ valeur_nominale`, hors périmètre, confirmé), et **une fois à l'Article 6** avec `type: "auto_profil_juridique"`, `champ: "nombre_actions"` — un total scalaire, comparable comme les autres champs de cette table. Le JSON documente même pourquoi ("Correction #8, audit 23/09/2026 : passé en auto... alors que `project_legal_profiles.nombre_actions` existe déjà et est déjà utilisé par le résolveur de l'Article 6"). Côté pacte, le préambule imprime aussi `nombre_actions` en `auto_profil_juridique`. **La ligne ci-dessus corrige l'exclusion précédente** — seules les occurrences par associé restent hors périmètre.

#### Collision d'ID `C-13` — investiguée et résolue (2026-09-29)

Mentionnée depuis le début du document comme contradiction non résolue entre les anciens fichiers abandonnés (`docs/analyse-explication-document/00`→`07`). Investiguée dans le code réel, pas seulement dans les docs.

**La collision** : deux définitions incompatibles du même identifiant, dans deux fichiers différents.
- `01-specification-analyse-explication.md` : `C-13` = `lecture_pdf_finale` — relire tout le PDF avec un LLM pour capter ce que les variables ne disent pas. Prévu uniquement pour le **Mode M2** (document uploadé), redondant en M1, **Phase 7**.
- `07-specification-concordance-valeurs-auto.md` (daté 28/09/2026) : `C-13` = un tool générique de "concordance des valeurs auto-remplies" — la même idée que la fusion actée dans cette spec, mesurée sur le coffre-fort réel (24 colonnes `project_legal_profiles`, 5 comparées à l'époque, 19 non couvertes, 28 écarts réels manqués sur 11 documents).

**Vérifié dans le code réel** : `C-13` n'est utilisé **nulle part** dans `agents/document_audit_agent/tools/` — les 7 tools actifs vont de `C-02` (`coherence_sections`) à `C-08` (`coherence_criteres`), `C-01` et `C-09`-`C-13` sont des identifiants réservés, jamais assignés. **Zéro collision en production** — c'est une collision entre deux documents de planification abandonnés, pas un bug de code.

**Ce que la lecture de `07` a quand même changé dans cette spec, vérifié point par point :**

1. **Corrigé** : `nombre_actions` doit être dans la table générique, contrairement à ce que la spec disait juste avant — voir la ligne ajoutée et la correction ci-dessus.
2. **Vérifié et confirmé non pertinent** : `07` propose de fusionner aussi `associe_hors_profil`/`apporteur_hors_profil` (`coherence_associes.py`) et `dirigeant_hors_profil` (`coherence_dirigeants.py`) dans le même tool générique, via un simple `comparateur: "liste"`. Vérifié dans le code réel de ces deux fichiers : ce sont des vérifications à plusieurs étapes (pool de noms connus construit à partir de 3 sources — associés, dirigeants **et représentants légaux** ; une regex qui découpe "Logo life, représentée par Ali be anli" en deux personnes distinctes ; une correspondance de nom floue via `contient_nom`/`_memes_personne`) — pas une comparaison scalaire réductible à une ligne de table déclarative comme `comparer_texte(profil, document)`. La décision déjà actée dans cette spec (garder ces deux fichiers séparés du tool générique) **tient** — `07` sous-estimait cette complexité dans son propre format de table.
3. **Confirmé, déjà aligné** : `07` exclut explicitement de sa fusion `repartition_totale_incoherente` (arithmétique interne, reste INT-1) et `duree_fonctions_non_comparable` (`"indéterminée"` traité comme un choix, pas une divergence) — les deux mêmes exclusions que cette spec avait déjà actées indépendamment.

**Conclusion** : la collision d'ID elle-même est purement historique (deux docs abandonnés, aucun impact code). Sa seule conséquence réelle sur cette spec est la correction de `nombre_actions` ci-dessus, trouvée en vérifiant `07` plutôt qu'ignorée. Le reste de la proposition plus large de `07` (fusion associés/dirigeants) a été examiné et écarté pour une raison technique vérifiée, pas par défaut.

#### INT — incohérence interne

Deux sous-catégories, actées le 2026-09-29 :
- **INT-1 — incohérence entre valeurs** : deux valeurs figées de ce même document se contredisent (ex : une somme qui ne fait pas 100%), ou une valeur requise est manquante à l'impression (ex : placeholder jamais rempli).
- **INT-2 — incohérence dans le texte imprimé lui-même** : défaut de rendu visible à la lecture (placeholder non résolu, renvoi cassé), sans comparaison à aucune référence externe (ni gabarit, ni profil).

Sur la base du critère 1-P.6 (jugement légal requis → interne ; fait certain sans interprétation → utilisateur), INT-2 reste côté utilisateur même si sa cause est presque toujours un bug de génération : les deux exemples ci-dessous sont des faits binaires, aucune interprétation légale nécessaire.

#### INT-3 — incohérence sémantique entre clauses (LLM) — ajoutée le 2026-10-03

**Tool manquant, signalé par l'utilisateur, confirmé crucial et vérifié dans le code.** Les 7 tools existants (INT-1/INT-2) ne comparent que des **valeurs** figées ou des **défauts de rendu** — aucun ne lit la **sémantique** de deux clauses pour voir si elles se contredisent (ex. durée de mandat fixée à 3 ans dans un article, 5 ans dans un autre). Famille **INT** (1.3 : "le document se contredit-il lui-même ?"), pas une 4ᵉ famille.

**Vérifié dans le code réel** : les fixtures de test (`agents/document_audit_agent/tests/test_contrat.py`, `test_persistance.py`) référencent déjà `Perimetre(code_controle="C-11", libelle="Contradictions", statut=PERIMETRE_NON_EFFECTUE)` — anticipé depuis le début, jamais construit. L'ancien doc abandonné `01-specification-analyse-explication.md` (§4.5-4.9) l'avait déjà conçu en détail (`C-11 contradictions`, `C-12 resolution_conflits`) avant qu'on reparte à zéro — repris et corrigé ci-dessous, pas adopté tel quel.

**Deux tools, un fichier, 3 phases séquentielles** — `contradictions_clauses.py` :

1. **Détection + justification (1 appel LLM, document entier, pas de découpage par lot)**. Contrairement à LEG (document × ~20 obligations, risque TPM réel), ici il n'y a qu'**un seul texte à lire une fois** — un statuts de 16-24 articles fait quelques milliers de tokens, loin de la limite TPM. Un découpage en lots (comme `01` le proposait, "fenêtres disjointes") créerait un vrai trou de couverture : une contradiction entre l'article 3 et l'article 20 serait invisible si les deux tombent dans des lots séparés — un coût qu'on n'a même pas besoin de payer ici. Le LLM reçoit tous les `BlocAudit` (texte + identifiant stable, ex. `ordre`) et renvoie, pour chaque contradiction trouvée : les identifiants des blocs en conflit (≥2) et une `justification` en langage clair.
2. **Localisation (code, jamais le LLM)**. Le tool résout chaque identifiant de bloc renvoyé en phase 1 vers sa page, son `article_reference`/`numero_affiche`, son `libelle` — en relisant les `BlocAudit` déjà extraits (Section 3). Jamais demandé au LLM : cette donnée est déjà certaine côté code, la lui faire répéter serait un risque d'hallucination inutile.
3. **Proposition de correction (dérivée, quasi gratuite)**. Pour chaque paire confirmée en phase 1, teste d'abord un petit cache de règles de doctrine contractuelle (`ReglesConflict`, 6-10 règles, ex. "la clause la plus spécifique l'emporte sur la clause générale", "la clause la plus récente l'emporte à contenu équivalent" — repris de `01` §4.7). LLM appelé uniquement si aucune règle ne matche, avec `confiance: faible` affichée. Toujours du **texte explicatif, jamais une valeur auto-appliquée** — l'agent ne réécrit jamais le document (1.2).

**Décision actée le 2026-10-03, après discussion** : la phase 3 n'est **pas** un tool générique partagé entre tous les tools de détection (LEG inclus). Sa logique (cache de règles de doctrine pour trancher "laquelle des deux clauses l'emporte") n'a aucun sens pour LEG (une obligation manquante n'a rien à faire primer sur elle) — un tool unique forcerait un branchement par famille, soit un fichier qui connaît les détails de toutes les autres, l'inverse d'une responsabilité claire. **Ce qui est réellement partagé entre `completude_obligations.py` (LEG) et `contradictions_clauses.py` (INT-3) : un module commun `llm_commun.py`** — le schéma de sortie commun (`message_court`/`message`/`gravite`/`confiance`/`incertitude`) et les garde-fous de prompt communs ("n'invente rien hors du texte fourni", "si pas sûr, ne signale pas", "liste vide = réponse valide") — exactement le rôle que joue déjà `compareurs.py` pour les comparateurs déterministes OBS, réutilisé sans qu'aucun tool ne connaisse la logique des autres.

**Correction actée sur 4.B (2026-10-03)**, trouvée en répondant à cette question : 1.4/4.B décrivaient un seul tool d'explication générique pour **toute** anomalie `source:'llm'`. Incohérent avec ce qui est déjà verrouillé : LEG produit sa propre justification dans son propre 2ᵉ appel (4.A), et INT-3 fait pareil en phase 1 — aucun des deux ne passe par un tool 4.B. **4.B est donc recadré** : réservé à justifier en langage clair une anomalie **déterministe** (`source:'code'`) quand un complément utile manque, jamais pour une anomalie LLM qui s'auto-explique déjà dans son propre tool de détection. Voir 4.B pour la version corrigée.

**Exécution et reproductibilité** : mêmes conséquences que LEG — 2ᵉ contrôle LLM de l'agent, exécution asynchrone (1.6), résultats mis en cache par `document_version_id` + version de prompt pour garantir la reproductibilité (1-P.1) malgré la non-déterminisme du LLM.

**Tools contenant au moins un check INT, par fichier :**

- **`coherence_sections.py`** — entièrement INT-1. Une section marquée obligatoire dans le gabarit reste vide ou partiellement remplie dans le document imprimé.
- **`coherence_capital.py`** — **après la fusion ci-dessus, entièrement INT-1** (la partie OBS `capital_divergent` migre vers le tool générique). Reste ici : le capital figé à la génération doit se retrouver quelque part dans le texte imprimé (`capital_non_imprime`, `capital_verification_impossible` si rien n'est lisible) ; et `capital_non_renseigne` (gravité BLOQUANT) — le capital n'a jamais été rempli à la génération, le document imprime un placeholder littéral ("(montant du capital social non renseigné)") au lieu d'une valeur. **Reclassé INT-1 le 2026-09-29** (même structure qu'une section obligatoire laissée vide dans `coherence_sections.py` — une valeur requise absente, pas une comparaison à une référence externe ; auparavant non classé).
- **`coherence_identite.py`** (devient le tool générique OBS `project_legal_profiles`, voir ci-dessus) — garde une partie INT-1 : dénomination, siège social, forme juridique, SIREN figés doivent apparaître dans le texte imprimé ; même distinction placeholder-jamais-rempli (**reclassée INT-1 le 2026-09-29**, même raisonnement que `capital_non_renseigne`) vs valeur illisible. *Nom du fichier à trancher lors de l'implémentation : garder `coherence_identite.py` (déjà le tool le plus riche) ou renommer pour refléter le nouveau périmètre élargi — pas une décision de spec, une question de nommage.*
- **`coherence_associes.py`** — mélange OBS (majoritaire, détail ci-dessous) / INT-1. Partie INT-1 : la somme des pourcentages de répartition entre associés doit faire 100% — fait arithmétique interne, aucune référence externe.
- **`coherence_valeurs.py`** — entièrement INT-1. N'implémente rien lui-même : réutilise 4 contrôles existants (`agents/document_generation_validation/tools/statuts`) — somme des apports cohérente, chronologie des dates dans un ordre logique, dirigeant nommé dans un article qui existe bien ailleurs dans le document, dispense de commissaire aux apports cohérente avec les autres valeurs.
- **`coherence_criteres.py`** — entièrement INT-2. Réutilise 2 contrôles (`agents/document_generation_validation/tools/commun`) — un placeholder `{{variable}}` non résolu resté visible dans le texte imprimé ; un renvoi cassé vers un article/section qui n'existe pas dans ce document (`correction_renvois` — seul des 7 tools qui écrit dans son contexte natif, à la génération ; en audit, lecture seule, ses tentatives de correction sont jetées).

`coherence_dirigeants.py` ne contient aucun check INT — entièrement OBS (détail ci-dessous).

**Contrôle INT ajouté (2026-09-29)** : identité arithmétique `nombre_actions × valeur_nominale = capital_social`. Vérifié dans le code : déjà appliqué et **bloquant à la génération** dans `statuts_sas_prevalidation.py` (le champ `valeur_nominale` y est obligatoire, et l'identité y est vérifiée avant toute génération de statuts) — donc structurellement redondant pour tout document généré après l'existence de cette règle. Ajouté côté audit uniquement comme **filet de sécurité pour les documents générés avant cette règle de prevalidation** — pas un contrôle censé normalement jamais se déclencher sur un document récent. Famille : INT-1.

**Point de vigilance transversal — classé en 4.C, pas 4.A (2026-09-29)** : les anomalies d'extraction produites en Section 3 (`trouve_dans_pdf`, `titre_absent`, `titre_duplique`, `ordre_incoherent`) ne sont lues par aucun des 7 tools — vérifié dans le code. Concrètement : si un bloc n'a pas pu être localisé dans le PDF, aucun tool ne le sait, et le contrôle qui en dépendait tourne quand même (ou reste simplement absent) au lieu d'être marqué "non exécuté" comme l'exige 1-P.2 (voir l'encart ajouté à cette section).

Ce n'est pas un défaut propre à un tool précis — les 7 peuvent tous être concernés, puisque n'importe lequel peut travailler sur un bloc non localisé. La correction ne doit donc pas être répétée dans chaque tool : elle doit être faite une seule fois, au niveau de l'orchestrateur (`rapport.py`, voir 4.C) — avant de lancer un contrôle sur un bloc, vérifier `trouve_dans_pdf` ; si c'est faux, marquer ce contrôle "non exécuté" pour ce bloc plutôt que de l'exécuter ou de l'ignorer silencieusement.

#### OBS — obsolescence

**Tools contenant au moins un check OBS, par fichier :**

- **Tool générique `project_legal_profiles`** (aujourd'hui `coherence_identite.py`, voir "Fusion" ci-dessus) — 13 champs comparés figé ↔ vivant : les 4 déjà en place (`legal_name`, `registered_address`, `legal_form`, `siren`), `capital_social` (absorbé depuis `coherence_capital.py`), les 6 nouveaux réellement imprimés (`objet_social`, `duree_societe`, `sigle`, `raison_d_etre`, `objectifs_ess`, `lieu_immatriculation`), `valeur_nominale`, et `nombre_actions` (ajouté le 2026-09-29 en vérifiant la collision `C-13`, occurrence Article 6/préambule uniquement) — table de correspondance complète ci-dessus (13 lignes ; `duree_societe` corrigé en statuts-only le 2026-09-29).
- **`coherence_associes.py`** — le plus riche des tools OBS restants, mais limité à l'existence, pas aux informations personnelles (voir gap ci-dessous) :
  - `apporteur_hors_profil` / `signataire_hors_profil` — un apporteur ou signataire du document non reconnu dans le profil actuel (et réciproquement, un associé du profil absent du document), par correspondance de nom contre le pool associés+dirigeants.
  - Somme des `pourcentage_capital` (part INT-1, voir ci-dessus).
- **`coherence_dirigeants.py`** — entièrement OBS, statuts uniquement (voir Section 2, `company_officers` non utilisé par le pacte). Compare, pour le premier président : `nom_complet_premier_president` ↔ `auto_nom_complet_associe`, `duree_fonctions_premier_president` ↔ `auto_duree_fonctions_officier`, `adresse_premier_president` ↔ `auto_adresse_associe`, contre `company_officers.role`/`nom_complet`/`duree_fonctions`/`adresse`. Point de conception : `"indéterminée"` (une durée non numérique) est traitée comme un choix documenté, pas une valeur manquante — `extraire_duree()` renvoie `None` plutôt que de deviner un nombre, pour que le contrôle dise "non comparable" plutôt que d'inventer une divergence. Même logique anti-faux-positif que `coherence_associes.py` : un président qui est aussi associé est vérifié contre les deux sources avant d'être signalé "hors profil".

**Gap confirmé et corrigé le 2026-09-29 — champs personnels des associés/dirigeants jamais comparés au profil vivant**

Constat de l'utilisateur, vérifié dans le code : les contrôles OBS actuels ne testent que l'**existence** d'un associé/dirigeant (plus, pour les associés, la somme `pourcentage_capital`) — jamais les autres informations personnelles écrites dans le pacte ou les statuts à son sujet. Si l'utilisateur modifie ces informations dans son profil après génération, aucune anomalie OBS n'est produite aujourd'hui alors que le document figé contient désormais une information obsolète.

Vérifié par grep exhaustif : zéro occurrence de ces champs dans `coherence_associes.py`, et un seul champ (`adresse`) couvert dans `coherence_dirigeants.py`. Vérifié aussi que ces champs sont réellement imprimés dans le document (`decisions_articles_statuts_sas.json`, `document_generation_service.py::_render_patron_associe_statuts`) — lus directement depuis la colonne vivante correspondante à la génération, exactement comme les champs déjà couverts.

**Extension actée pour `coherence_associes.py`** — ajouter, en plus de `nom_complet` (déjà fait) :

| Type d'associé | Champs à comparer figé ↔ vivant |
|---|---|
| Personne physique | `date_naissance`, `lieu_naissance`, `nationalite`, `adresse`, `situation_et_regime_matrimonial` |
| Personne morale | `type_societe`, `capital_social`, `siege_social`, `lieu_immatriculation`, `numero_siren`, `representant_prenom`, `representant_nom`, `representant_qualite` |

**Extension actée pour `coherence_dirigeants.py`** — portée plus limitée, contrainte par le schéma réel de `company_officers` (vérifié colonne par colonne) :

- **Président personne physique** : `company_officers` ne possède **aucune** colonne `date_naissance`/`lieu_naissance`/`nationalite`/`situation_et_regime_matrimonial` — seule `adresse` (déjà couverte) est extensible pour ce cas. Pas d'extension possible sans ajouter ces colonnes au modèle (hors périmètre de cette spec).
- **Président personne morale** : gap distinct, découvert en vérifiant le gabarit — un patron dédié existe (`premier_president_personne_morale`, `decisions_articles_statuts_sas.json`) et imprime `denomination_sociale_premier_president`, `forme_juridique_premier_president`, `capital_premier_president`, `siege_social_premier_president`, `numero_siren_premier_president`, `nom_complet_representant_premier_president`, `adresse_representant_premier_president`. Ces champs existent tous comme colonnes sur `company_officers` (`denomination_sociale`, `forme_juridique`, `capital_social`, `siege_social`, `siren`, `representant_nom`/`representant_prenom`) et sont aujourd'hui **entièrement non vérifiés** — aucun des 3 checks actuels (`VARIABLES_NOM`, durée, adresse) ne couvre ce cas. À ajouter.

*Note* : ces deux extensions (associés/dirigeants) restent dans leurs fichiers respectifs, pas fusionnées avec le tool générique `project_legal_profiles` — la logique par associé (variables suffixées `#1`/`#2`, branchement personne physique/morale) est structurellement différente d'une comparaison scalaire simple. Une éventuelle généralisation à ce niveau est une question distincte, non tranchée ici.

#### Récapitulatif — aucun nouveau fichier OBS créé (2026-09-29)

Toutes les extensions OBS de cette session (table de correspondance `project_legal_profiles`, fusion `coherence_capital.py`, extensions associés/dirigeants) élargissent des tools existants — **aucun nouveau fichier créé**, le nombre de fichiers OBS reste 4.

| Tool | Avant cette session | Après | Nouveau fichier ? |
|---|---|---|---|
| `coherence_identite.py` | 4 champs (`legal_name`, `registered_address`, `legal_form`, `siren`) | Devient le tool générique `project_legal_profiles`, **13 champs** | **Non** — extension du même fichier |
| `coherence_capital.py` | `capital_divergent` (OBS) + 3 checks INT-1 | Sa partie OBS **migre** vers `coherence_identite.py` ; ne garde que ses 3 checks INT-1 (devient un tool INT pur) | **Non** — perd du contenu, n'en gagne pas |
| `coherence_associes.py` | Existence (`apporteur_hors_profil`/`signataire_hors_profil`) + `nom_complet` | + 5 champs personne physique, + 8 champs personne morale | **Non** — extension du même fichier |
| `coherence_dirigeants.py` | Existence, durée, `adresse` | + gap président-personne-morale (7 champs) | **Non** — extension du même fichier |

Cohérent avec la décision actée plus haut ("Scission physique des fichiers mélangés") : le champ `famille` suffit à distinguer INT/OBS/LEG dans la donnée, pas besoin de fichiers séparés par famille.

#### LEG — complétude légale

**Correction du 2026-10-04** : une version provisoire avait élargi cette famille pour y rattacher `risques_clauses.py` (détection de clause à risque). Sur demande explicite de l'utilisateur, ce rattachement est annulé — `risques_clauses.py` n'est pas spécifié ici, voir Section 7 (perspective, non rattachée à une famille). **LEG reste uniquement la complétude des obligations légales**, un seul tool, un seul fichier : `completude_obligations.py`.

**Aucun contrôle actif en v1** (1-P.4) — mais la spec doit dire quel tool sera construit, pas seulement constater qu'il n'existe pas encore. Un seul tool, un seul fichier, entièrement LEG : `completude_obligations.py`. Concerne uniquement les statuts (Q1-bis, 1.10) — jamais le pacte, structurellement, pas seulement en v1.

**Révision du 2026-09-29** : la conception ci-dessous (reprise de l'ancien doc `01-specification-analyse-explication.md` §4.2) a été écartée après discussion — remplacée par la conception qui suit, "Option B". Raison du changement : la conception initiale reposait sur un `ancrage` (mappage manuel obligation → `code_section`/`article_reference`) pré-construit à la collecte. Ce mappage est **impraticable** : il faudrait, pour chaque obligation légale, décider à l'avance dans quelle clause du clausier Wink elle *doit* apparaître — alors que le clausier évolue et qu'une même obligation peut être couverte par des formulations différentes selon les choix de rédaction. Même lesson déjà apprise côté OBS (doc 07, `claude/document-audit-agent-specification.md` 4.A) : un référentiel énuméré à la main (ici, un mappage figé) ne peut pas rester exhaustif.

**Conception retenue — Option B : vérification par le contenu réellement imprimé, pas par mappage.**

**1. Collecte (donnée à préparer, pas un comportement du tool)** — table `obligations_documentaire`, peuplée une fois, en amont, hors périmètre v1 (1-P.4). **Correction par rapport à la V1 de cette section** : seulement 3 colonnes, aucune `ancrage` ni `gravite_si_manquante` pré-assignée (les deux sont supprimées, voir pourquoi plus bas) :

| Colonne | Rôle |
|---|---|
| `document_type` | `'statuts'` uniquement — contrainte `CHECK`, jamais `'pacte_fondateurs'` (Q1-bis) |
| `obligation` | Le texte de l'exigence légale, lisible par l'utilisateur (ex. "La durée de la société doit être mentionnée") |
| `base_legale` | Référence citée (ex. "Art. 1835 Code civil") |

**Pourquoi `ancrage` disparaît** : à la collecte, on ne peut pas savoir à l'avance dans quel article du document généré une obligation *sera* traitée — ça dépend de la rédaction réelle, pas d'un plan fixe. La vérification doit donc chercher dans le document entier, pas dans une case pré-désignée.

**Pourquoi `gravite_si_manquante` disparaît de la table** : ce n'est pas une donnée déductible à l'avance — c'est un jugement, produit uniquement au moment où une obligation s'avère manquante, par le LLM qui fait la vérification (détail à l'étape 4 ci-dessous). La mettre en colonne figée présupposerait une gravité même pour les obligations toujours respectées, ce qui n'a pas de sens.

**Pourquoi `source_verification` et `type_verification` disparaissent aussi** : ces deux colonnes servaient à piloter une vérification déterministe (`presence_texte` vs `presence_donnee`, routée par source). Avec Option B, la vérification est systématiquement "le LLM a-t-il trouvé cette obligation traitée dans le texte du document" — une seule méthode, pas de branchement à stocker.

**2. Comportement du tool, au moment de l'audit — traitement par lots ("lots d'articles"), verrouillé le 2026-09-29 :**

Contrainte de départ : un document statuts compte typiquement ~16 articles et la table `obligations_documentaire` ~20 obligations. Deux designs écartés, et pourquoi :
- **Un seul appel LLM, tout le document + toutes les obligations dans un seul prompt** → risque réel d'épuiser le TPM (token budget par minute) sur un document long, et un prompt aussi chargé produit une réponse moins fiable (le LLM "perd" des obligations en route).
- **Une boucle obligation × article (vérifier chaque obligation contre chaque article séparément)** → ~16 × 20 ≈ 320 appels LLM par audit. Anti-pattern RPM (équivalent d'un N+1 côté requêtes) : explose la limite de requêtes par minute avant même de parler de coût.

**Design retenu — traitement par lots de ~5 articles, en réutilisant le pattern déjà présent dans l'ancien doc abandonné `01` (§4.6, C-10 `risques_clauses`, "lots de 5 clauses")** :
1. Découper la liste des `BlocAudit` (Section 3) du document en lots de ~5 articles.
2. **1 appel LLM par lot** : le texte des articles du lot (avec leur `code_section`/`libelle`) + la liste complète des `obligations_documentaire` pour ce `document_type`. Réponse structurée demandée : pour chaque obligation, `couverte_dans_ce_lot: bool` et, si vraie, quel `code_section` la couvre.
3. **Agrégation** : une obligation est "respectée" si couverte dans **au moins un** lot — sinon elle reste candidate "manquante" après le dernier lot.
4. **1 appel LLM supplémentaire, restreint aux obligations encore non confirmées après tous les lots** : demande au LLM de juger, pour chacune, la gravité (`bloquant`/`important`/`mineur`) et de rédiger une justification — jamais pré-écrit (correction actée ci-dessus).
5. **1 anomalie LEG par obligation confirmée manquante**, `source:'llm'`, avec la gravité et la justification de l'étape 4.

**Coût par audit** : `nombre_de_lots` appels, +1 seulement s'il y a au moins une obligation manquante — ex. ~4-5 appels pour un statuts de 16 articles (lots de 5), contre les ~320 du design écarté.

**3. Conséquence sur le modèle d'exécution** : LEG est le premier contrôle LLM de l'agent — bascule l'exécution en asynchrone, voir 1.6 (révisé le 2026-09-29).

**4. Reproductibilité (1-P.1) — cache, pas re-calcul à chaque audit** : un appel LLM n'est pas parfaitement déterministe même à température 0 ; sans précaution, auditer deux fois le même document pourrait donner deux listes d'anomalies LEG différentes, violant 1-P.1. **Décision : mettre en cache le résultat de chaque lot et le jugement de gravité**, clé `sha256(document_version_id | lot_id ou obligation_id | version_prompt)` — en réutilisant le pattern déjà présent dans l'ancien doc `01` (§4.6, table `cache_contenus_juridiques`, explicitement qualifiée *"un cache, pas un référentiel"* : pas de validation humaine requise, seulement invalidée quand `version_prompt` change). Un audit répété sur un `document_version_id` inchangé relit le cache plutôt que de rappeler le LLM — même résultat garanti, coût nul en LLM au 2ᵉ audit.

**Vérifié dans le code réel (2026-09-29), pour confirmer l'état actuel, toujours valable après cette révision** :
- Aucun fichier `tools/` LEG n'existe encore — les 7 fichiers actuels (`coherence_*.py`) sont tous INT et/ou OBS.
- `ContexteAudit.obligations` (`contexte_audit.py`) existe déjà comme champ **prêt à recevoir** les lignes de `obligations_documentaire`, vide aujourd'hui — le code documente lui-même pourquoi : *"la collecte est la phase 4. Un contrôle qui ne trouve rien à énumérer doit le DIRE, pas passer pour « tout est en ordre »"* — même discipline que le garde-fou 1, déjà présente dans le code avant même que LEG soit actif.
- `code_controle` : les 7 tools actifs utilisent `C-02` à `C-08`. `C-01` est réservé, inutilisé — cohérent avec ce que `01` lui avait déjà attribué (`completude_obligations` = `C-01`). Pas une décision de cette spec (le système `C-01..C-13` est abandonné, remplacé par `famille`), juste une note pour l'implémentation. Toujours valable : seul le comportement interne du tool change, pas son identifiant.

**Point de vigilance, à ne pas confondre avec `coherence_sections.py` (INT-1)** : ce tool vérifie que les sections obligatoires **réellement imprimées** dans ce document ne sont pas vides. LEG vérifie une chose différente : qu'une mention légalement requise **existe quelque part dans le document**, imprimée ou non. Différent aussi de la complétude structurelle (1-P.4, interne uniquement) : LEG compare à un référentiel légal externe (`obligations_documentaire`), la complétude structurelle compare le document à son propre gabarit `obligatoire` — deux référentiels différents, deux tools différents, aucun des deux implémenté aujourd'hui.

**Restant à décortiquer pour 4.A** : rien sur la conception — LEG spécifié (collecte, comportement par lots, cache, modèle d'exécution). Reste à écrire au moment de l'implémentation : le prompt exact de chaque appel LLM (par-lot et jugement de gravité), hors périmètre d'une spec.

### 4.B — Tool d'explication (LLM) — RECADRÉ le 2026-10-03

**Portée corrigée** : ce n'est **pas** un tool générique qui justifierait toute anomalie `source:'llm'` — 1.4 le décrivait ainsi à l'origine, mais c'est devenu faux dès que LEG et INT-3 (4.A) ont été conçus : les deux produisent leur propre justification dans leur propre tool de détection (LEG : 2ᵉ appel LLM restreint aux obligations manquantes ; INT-3 : phase 1 du même appel qui détecte). Aucun des deux ne délègue à un tool externe, et ça ne doit pas changer — voir la justification en 4.A (INT-3) sur pourquoi un tool partagé romprait la responsabilité unique de chaque tool de détection.

**Portée réelle de 4.B** : justifier en langage clair une anomalie **déterministe** (`source:'code'`, les 7 tools INT/OBS actuels) quand `message`/`consequence` a besoin d'un complément rédigé plutôt que d'un texte figé — ex. transformer un code technique en phrase lisible pour l'entrepreneur (1-P.5, registre du rapport). **Non implémenté en v1** : les 7 tools déterministes rédigent aujourd'hui leur `message` directement, sans LLM — ce tool n'est utile que si un besoin réel de reformulation apparaît. Rien dans le code actuel de `agents/document_audit_agent/` ne correspond à ce tool — à spécifier si ce besoin se confirme.

### 4.C — Orchestrateur (ce n'est pas un tool de détection) — RENOMMÉ et ENTIÈREMENT REMPLI le 2026-10-03

**Correction de nommage actée avec l'utilisateur** : "tool d'assemblage" était un nom trompeur — 4.C n'est pas un tool qui détecte quoi que ce soit, c'est **l'orchestrateur** : il appelle les tools de 4.A, isole leurs pannes, calcule le `perimetre`, construit et persiste le rapport final. Appelé en dernière étape, depuis une API (le bouton "auditer" de l'interface), pas depuis un autre tool.

**Déjà construit, vérifié dans le code réel — pas à écrire depuis zéro** :
- `agents/document_audit_agent/document_audit_agent.py::auditer(contexte) -> RapportAudit` — point d'entrée de l'agent, c'est littéralement l'orchestrateur déjà décrit par 4.C, pas un fichier séparé à créer.
- `agents/document_audit_agent/rapport.py` — le modèle de données (`RapportAudit`, `Perimetre`), avec la discipline "jamais de verdict" déjà documentée et testée dans le code lui-même.
- **Isolation des pannes (1-P.1)** : déjà implémentée — `try/except` autour de chaque `controle.executer(...)`, un contrôle qui lève devient `Perimetre(statut=NON_EFFECTUE, detail=...)`, les autres continuent.
- **Ordre fixe et reproductible** : `CONTROLES_PAR_DOCUMENT`, jamais choisi par un LLM.
- **Contrat déjà en place pour un tool de détection**, que `completude_obligations.py` (LEG) et `contradictions_clauses.py` (INT-3) devront respecter pour s'intégrer sans changer l'orchestrateur : `executer(contexte, anomalies_existantes) -> list[Anomalie]` + attributs `CODE_CONTROLE`/`LIBELLE`/`NOM` + un hook optionnel `note_perimetre(contexte) -> str | None`.
- **2 mécanismes déjà présents, non documentés jusqu'ici dans cette spec** : un dédoublonnage des anomalies identiques (`_dedupliquer`, regroupe par code+valeur+message — évite d'afficher 4 fois la même alerte sur 4 sections) ; une détection de "profil inexploitable" (`_profil_exploitable` — si le projet n'a aucune donnée de référence, un contrôle OBS qui renvoie une liste vide doit dire "rien à comparer", pas laisser croire "tout est conforme").

**Le vrai travail à faire — le delta, pas une réécriture :**

1. **Sync + async, pas encore géré.** `auditer()` est une boucle 100% synchrone. LEG et INT-3 (asynchrones, 1.6) ne peuvent pas y entrer sans la bloquer pendant plusieurs appels LLM. **Décision** : `auditer()` reste pour les 7 contrôles synchrones (INT-1/INT-2/OBS), retourne et persiste le rapport immédiatement avec `statut='en_cours'` si LEG/INT-3 font partie du périmètre de ce `document_type`. Un second mécanisme (job) lance LEG/INT-3 en arrière-plan, puis **met à jour la même ligne** `document_audits` (jamais une nouvelle) une fois fini — nouvelles anomalies et entrées de périmètre ajoutées, `statut` recalculé via `finaliser()`.
2. **1-P.2 toujours pas implémenté, confirmé en relisant le code.** Aucun contrôle ne lit `trouve_dans_pdf` avant de tourner sur un bloc. **Décision, déjà actée** : vérifier `trouve_dans_pdf` avant de lancer un contrôle sur un bloc ; si faux, marquer "non exécuté" pour ce bloc plutôt que de l'exécuter ou de l'ignorer silencieusement. Règle unique au niveau de l'orchestrateur, pas dupliquée dans chaque tool de détection.
3. **Bug trouvé en lisant le code, pas lié à LEG/INT-3 mais dans le même fichier** : `CONTROLES_PAR_DOCUMENT["pacte_fondateurs"]` contient aujourd'hui `coherence_dirigeants` — contredit Section 2 (verrouillée : `company_officers` est statuts-only, aucun contrôle dirigeants ne doit exister pour le pacte). À corriger : retirer `coherence_dirigeants` de la liste pacte.

## 5. Format de sortie — ENTIÈREMENT REMPLI le 2026-10-03

**Méthode** : repartir de ce que chaque tool produit réellement (vérifié dans `anomalie.py`), pas du schéma existant tel quel — puis identifier le delta réel, pas une réécriture.

### 5.1 — Les 4 formes de sortie réelles, par famille (rappel, base de toute la section)

- **INT-1/INT-2** (7 tools déterministes) : 1 seule cible, `valeur_actuelle` (ce qui est imprimé), parfois `correction_proposee`, `source='code'`, `confiance='haute'`.
- **OBS** (`project_legal_profiles`, associés, dirigeants) : 1 seule cible — mais **aucun champ dédié pour la valeur vivante actuelle** ; seul `valeur_actuelle` (la valeur figée/imprimée) existe, la valeur vivante du profil n'a de place que noyée dans le texte libre de `message`. Or OBS n'a de sens que comme comparaison de deux valeurs.
- **LEG** (`completude_obligations.py`, à construire) : aucune cible dans le document (l'obligation n'est nulle part) — `cible_type='document'` existe déjà pour ce cas, rien à ajouter. `base_legale`, gravité jugée par le LLM, jamais `confiance='haute'`.
- **INT-3** (`contradictions_clauses.py`, à construire) : a besoin d'**au moins 2 cibles** (les blocs en conflit) — `cible` est aujourd'hui singulier, non géré. `regle_resolution` existe déjà, avec ce commentaire exact dans le code : *"en cas de conflit entre deux blocs, laquelle l'emporte et pourquoi, alimenté par le cache de doctrine, jamais par l'improvisation du modèle"* — c'est déjà le champ pour la proposition de correction d'INT-3 (phase 3), rien à ajouter.

### 5.2 — Schéma `document_audits` (1 changement)

Retirer la `UniqueConstraint("document_version_id")` existante (migration) — pour respecter **1-P.3**, verrouillé et confirmé le 2026-10-03 : *"chaque clic sur auditer crée un nouveau rapport (nouvelle ligne document_audits), l'historique reste consultable — aucun rapport n'est écrasé."* La table actuelle, et son propre commentaire ("relancer sur la même version doit échouer ou régénérer, jamais s'empiler"), contredisaient 1-P.3 — contradiction trouvée en lisant le code, tranchée en faveur de 1-P.3, pas de la table. Le reste du schéma (`perimetre`, `compteurs`, `statut`, `analyse_le`, `duree_ms`, `message_statut`) correspond déjà à ce qu'on a spécifié, rien d'autre à changer.

### 5.3 — Schéma `document_audit_anomalies` (3 colonnes à ajouter, migration)

| Colonne à ajouter | Rôle | Pourquoi |
|---|---|---|
| `famille` (`INT`/`OBS`/`LEG`) | Distingue les 3 familles dans la donnée | Déjà décidé en 4.A pour l'objet `Anomalie` en mémoire, jamais répercuté dans la table réelle (vérifié : absente des deux) |
| `cibles_additionnelles` (JSONB, liste) | Les blocs en conflit en plus du bloc principal (`cible`) | INT-3 a toujours ≥2 cibles ; `cible` reste le bloc principal, compatible avec les 7 tools actuels qui n'en ont jamais eu qu'un |
| `valeur_vivante` | La valeur actuelle du profil, séparée de `valeur_actuelle` (la valeur imprimée/figée) | Pour OBS : affiche "imprimé : Paris / actuellement : Lyon" au lieu de le laisser dans le texte libre de `message` |

**Rien d'autre à ajouter** : `base_legale`, `correction_proposee`, `reformulation_proposee`, `regle_resolution`, `qui_intervient` existent déjà et couvrent LEG/INT-3 tels qu'on les a conçus.

### 5.4 — Organisation du rapport affiché (écran et PDF, même structure)

Les 3 familles répondent à 3 questions différentes (1.3) : *le document se contredit-il lui-même (INT) ? correspond-il encore au projet actuel (OBS) ? manque-t-il une mention légale (LEG) ?* Les mélanger dans une seule liste force l'utilisateur à deviner à quelle question chaque ligne répond.

1. **En-tête** : type de document, date, statut global, compteurs par gravité (déjà existant).
2. **Périmètre** : une ligne par famille, effectué/sans anomalie/avec anomalies/non effectué (déjà existant).
3. **3 sections d'anomalies, une par famille** (INT/OBS/LEG), triées par gravité à l'intérieur de chacune — nouveau, remplace une liste à plat.
4. Dans chaque anomalie affichée, 3 zones constantes quelle que soit la famille : **où** (1 ou plusieurs cibles cliquables), **quoi** (message), **pourquoi/correction** (base légale, justification, ou proposition de résolution).

**Le PDF n'est pas un format séparé** : même structure exactement, juste un autre rendu (un template qui consomme les mêmes champs) — pas de nouvelle donnée à préparer pour lui, pas de 2ᵉ responsabilité pour l'orchestrateur.

## 6. Plan de tests et critères de non-régression — REPORTÉ après implémentation (décision du 2026-10-04)

**Décision :** cette section n'est pas rédigée à l'avance. Les critères de tests et de non-régression seront écrits tool par tool, juste après l'implémentation de chaque tool (LEG, INT-3, split sync/async, migrations), en s'appuyant sur son contrat réel (`executer()`, `CODE_CONTROLE`, tests existants `test_contrat.py`/`test_persistance.py`) plutôt que sur une anticipation abstraite avant que le code existe — pour éviter de répéter l'écart constaté ailleurs dans cette session entre une spécification écrite trop tôt et la réalité du code une fois lu.

Contenu prévu, à rédiger au fil de l'implémentation : jeu de documents de test, tests de non-régression non négociables (document jamais modifié, zéro appel LLM pour les contrôles déterministes, isolation des pannes), lien avec 1-P.1.

## 7. Hors périmètre explicite — ENTIÈREMENT REMPLI le 2026-10-04

Liste consolidée de tout ce qui est volontairement exclu de la v1 — chaque point découle d'une décision déjà verrouillée ailleurs dans cette spec, rassemblée ici pour qu'un lecteur n'ait pas à reconstituer le périmètre en relisant tout le document.

1. **Conformité du pacte à un modèle type (ex-checklist Bpifrance)** — exclue : contredit Q1-bis (le pacte est 100% librement négociable, aucune obligation légale ne s'y applique).
2. **Génération ou réécriture automatique de clauses** — l'agent audite, il ne génère jamais de contenu depuis zéro (1.2).
3. **Application automatique d'une correction proposée** — toute proposition (LEG, INT-3 via `regle_resolution`, 4.B) reste un texte explicatif pour l'utilisateur, jamais appliquée seule au document (1.2 + décision INT-3 du 2026-10-03).
4. **Exhaustivité structurelle de LEG au-delà du périmètre v1** — 1-P.4 : LEG vérifie la couverture des obligations listées dans `obligations_documentaire`, pas une revue juridique complète ; ce qui reste hors-liste n'est pas remonté à l'utilisateur.
5. **Un verdict global "document conforme" / "aucun risque"** — garde-fou n°1, re-listé ici explicitement comme périmètre exclu (pas seulement comme garde-fou transversal) pour qu'un lecteur de cette seule section le voie sans relire la Section 1.
6. **`risques_clauses.py` — détection de clause à risque — PERSPECTIVE, non intégrée à une famille, non implémentée en v1 (spécifiée le 2026-10-04)**

   **Statut** : spécifiée entièrement ici, pour ne pas perdre la conception, mais **volontairement non construite dans cet incrément et volontairement non rattachée à INT/OBS/LEG** — décision explicite de l'utilisateur. Rattachement à une famille à trancher seulement si le tool est repris en M2/I2.

   **Gap signalé par l'utilisateur, vérifié dans le code avant de répondre (même discipline que C-13/INT-3)** : aucune fixture, aucun test n'anticipe ce contrôle — contrairement à INT-3 (`C-11` en `NON_EFFECTUE`), `risques_clauses` n'était même pas un stub. L'ancien doc `01` (§4.5-4.6) l'avait conçu (`C-10 risques_clauses`) mais jamais repris quand la spec a redémarré de zéro.

   **Ce que le tool vérifierait** : pour chaque clause présente dans le document, le mécanisme juridique qu'elle encode porte-t-il un risque de rédaction/interprétation, et ce risque est-il **réellement activé** par la situation concrète de cette entreprise ? Ce n'est ni INT (pas une contradiction entre deux clauses), ni OBS (pas une comparaison figé-vs-vivant sur un champ), ni LEG tel que spécifié aujourd'hui (la clause est présente, le risque est qu'elle soit mal adaptée à la situation — pas qu'une obligation manque).

   Exemple : une clause de préemption totale n'est un risque réel que si un associé a une probabilité réelle de céder ses titres — sinon la clause est valide mais sans conséquence pratique.

   **Données réelles déjà en base, vérifiées dans le code (pas de fichier JSON lu à l'exécution — confirmé via `contract_clause_library_service.py`/`clause_validity_criteria_service.py`, persistance pure, aucun appel IA/fichier)** :
   - `contract_clauses_library` : `texte_clause` (template), `source_modele`, `code_clause`
   - `clause_validity_criteria` : `base_legale`, `valeur_limite` (JSONB — les seuils durs sont déjà bloqués en déterministe à la génération, pas le sujet de ce tool)
   - `document_generation_variable_values.code_clause` : permet de savoir, pour un document donné, quelles clauses types ont réellement été utilisées — la jointure qui rendrait ce tool faisable

   **Conception imaginée en 2 couches, pour éviter de recalculer le même risque générique à chaque audit (même logique anti-gaspillage RPM/TPM que LEG)** :

   1. **Couche 1 — risque générique de la clause type (mise en cache, partagée entre tous les documents qui utilisent cette clause)** : 1 appel LLM par clause type, en entrée `texte_clause` (template, pas le texte imprimé — le mécanisme juridique générique ne dépend pas du document précis) + `base_legale` + `source_modele`. **Clé de cache : hash(`code_clause` + `texte_clause` + `base_legale` + `version_prompt`)** — pas seulement `code_clause`, pour qu'une correction du texte ou du `base_legale` invalide automatiquement le cache. **Déclenchement : lazy**, au premier audit qui a besoin de cette clause (cache miss → 1 appel LLM, résultat mis en cache ; cache hit → 0 appel). Pas de job de pré-calcul séparé.

   2. **Couche 2 — activation (jamais cachée, tourne à chaque audit)** : 1 appel LLM par lot de ~5 clauses présentes dans le document, avec en entrée le risque générique (couche 1), le profil vivant de l'entreprise, **et le texte réellement imprimé de la clause, lu depuis `BlocAudit` (extraction PDF, Section 3) — jamais depuis `document_generation_variable_values` ou le template**. Point corrigé en discussion : une première version lisait le template pour l'activation aussi — contraire au garde-fou 5 (le texte doit toujours venir de l'extraction PDF, jamais reconstruit), déjà la raison pour laquelle C-09 juge le texte final du PDF et pas les données de génération. Réponse demandée : `active: bool` + `justification`.

   **Reste hors scope de cette spec si jamais repris** : rattachement à une famille (INT/OBS/LEG ou 4ᵉ famille) ; le prompt exact des deux couches ; décision sur l'identifiant `CODE_CONTROLE` (réservé `C-10` dans l'ancien doc `01`, à confirmer ou abandonner comme `C-01`/`C-11` l'ont été).
