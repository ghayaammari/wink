# Wink — Contexte du projet (état réellement implémenté)

> Plateforme d'accompagnement de l'écosystème startup français (entrepreneurs, chercheurs, investisseurs), propulsée par l'IA générative. **Ce fichier ne décrit que ce qui existe dans le code** (audit du 06/10/2026). Il ne contient aucun service planifié. Journal détaillé par service : `docs/documentation-implementation.md`. Décisions : `docs/DECISIONS.md`.

---

## 1. Contexte et vision

Wink est développé dans le cadre d'un **projet de stage** sur le thème *« L'IA Générative au service des usages institutionnels »*. Il accompagne un entrepreneur français dans la création et le développement de sa startup avec des agents IA capables de répondre à ses questions réglementaires, juridiques et stratégiques.

- **Portée géographique** : France uniquement (cadre légal et sources français).
- **Règle produit centrale** : aucune réponse réglementaire sans source précise et vérifiable ; le copilot n'invente ni obligation ni chiffre. Les corpus sont collectés à l'avance, validés par un humain, puis vectorisés (pas de génération réglementaire à la volée).
- Wink connecte aussi **le chercheur** (valorisation de ses travaux) et **l'investisseur** (offres de financement, startups correspondantes).

---

## 2. Stack technique (en place)

| Couche | Technologie |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, react-router-dom v7, react-pdf, `@react-oauth/google` |
| Backend | FastAPI, SQLAlchemy, Alembic (migrations) |
| Base de données | PostgreSQL via Supabase, avec embeddings (table `content_embeddings`) |
| Authentification | Email + mot de passe, Google OAuth ; JWT d'accès (30 min) + refresh token opaque haché avec rotation |
| LLM | Groq (Pixtral pour l'extraction VLM, gpt-oss et Qwen pour le texte), config centralisée `agents/config/llm_config.yaml` et `prompts.yaml`, pool de clés `agents/shared/groq_runtime/` |
| Génération de fichiers | `reportlab` (PDF), `python-pptx` (PPTX) |
| Stockage | Cloudinary (décision actée, optionnel) ; documents versionnés en base |

---

## 3. Architecture (dossiers existants)

```
wink/
├── frontend/src/   shared/ · entrepreneur/ · chercheur/ · investisseur/ · admin/
├── backend/        shared/ (auth, knowledge_base) · entrepreneur/ · chercheur/ · investisseur/ · matching/
├── agents/         orchestrator · administrative_agent · compliance_agent · contract_agent(+_v2)
│                   agent_pacte_fondateur · document_audit_agent · document_generation_validation
│                   matching_agent · pitch_deck_agent · ingestion · config · shared
├── scrapers/       cnil · inpi · legifrance · guichet_unique · eu_ai_act · mdr_dispositifs_medicaux
│                   anssi · bpifrance · bpifrance_encyclopedie · cci_paris_idf · france_assureurs
│                   economie_gouv · service_public · judilibre · jal_reference · recherche_entreprises · shared
└── docs/ · plan/
```

Règles : un dossier par acteur (`models/`, `routes/`, `services/`, `schemas/`), un fichier par table, `routes/` et `services/` frères, scrapers organisés par source externe. Routes publiques du frontend dans `shared/pages/`, composants groupés par fonctionnalité dans `shared/components/<fonction>/`.

---

## 4. Services implémentés

### 4.1 Commun aux 3 acteurs

- **0.0.1 Création de compte** : inscription et connexion par email ou Google, rôle choisi une seule fois, déconnexion, rafraîchissement de session, mot de passe oublié et réinitialisation, `GET/PATCH /auth/me`.
- **Page d'accueil publique** (visiteur non connecté, route `/`) : présentation de Wink et accès à l'inscription et à la connexion. *Créée le 06/10/2026 ; son texte marketing doit être aligné sur ce fichier.*
- **Tableaux de bord par rôle** avec navigation, page de profil, redirection post-connexion selon le rôle.

### 4.2 Entrepreneur

**Onboarding et projet (I0)**

- **0.0.2 Présentation de l'idée** : texte libre ou import PDF avec extraction automatique (VLM puis LLM), champs extraits à relire dans `project_field_values`.
- **0.0.3 Questions contextuelles** : secteur, cofondateurs et levée, technologies et proposition de valeur, localisation, vitrine publique (logo, site).
- **0.0.4 Profil entrepreneur** : table de liaison utilisateur ↔ projets ; le contenu métier vit dans le projet. Page « Mon projet » : informations générales, légales, équipe et capital, dirigeants, vitrine publique.
- **Associés et dirigeants** : gestion des associés (personnes physiques et morales, régime matrimonial, apports) et des dirigeants.
- **Vérification croisée SIREN/SIRET** (numéro provisoire 1.1.18) : confirmation du SIREN auprès de l'API Recherche d'Entreprises.
- **Coffre-fort documentaire** : documents versionnés (liste, téléchargement, historique de versions).

**Création juridique (I1)**

- **1.1.2 Disponibilité du nom** : vérification croisée dénomination (Recherche d'Entreprises) et marque (INPI), historique des vérifications, intégrée au plan d'action.
- **1.1.3 / 1.1.13 Pacte de fondateurs** : moteur de génération guidée avec relecture humaine, complétude des données, copilot d'explication des clauses et articles.
- **1.1.4 Statuts SAS (v1)** : même moteur, `document_type="statuts"`, pré-validation, règles de validité, agent de validation post-rédaction, numérotation des articles, explications par article.
- **1.1.5 Annonce légale (v1)** : rédaction (modèle fixe, art. R210-4), validation par l'entrepreneur, liste des journaux habilités du département, dépôt de l'attestation. **Pas de transmission automatique** (voir `DECISIONS.md`).
- **1.1.11 Plan d'action pré-création** : roadmap de 24 étapes en 5 groupes, statuts, déverrouillage en cascade, preuve documentaire par étape, filtrage selon le profil du projet.
- **1.1.17 Audit de documents** : cohérence et complétude du pacte et des statuts du coffre-fort (identité, associés, capital, dirigeants, valeurs, contradictions de clauses, obligations documentaires). Contrôles déterministes rapides, puis contrôles LLM, progression en direct, rapport PDF, signalement, historique.

**Conformité et normes (I2, EPIC-03)**

- **3.3.1 Diagnostic RGPD** : profil de données, obligations, diagnostic, score, rapport PDF.
- **3.3.4 AIPD** : détection du besoin et analyse guidée.
- **3.3.5 / 3.3.6 Secteur** : détection du secteur, classification et analyse d'écart (gap analysis) par chapitre pour **HealthTech (MDR)** et **FinTech**, avec score et rapport PDF.
- **3.3.11 Certification SecNumCloud** : obligations, diagnostic, score, estimation.
- **3.3.12 Classification AI Act** : profil, classification de risque, obligations, diagnostic, score, rapport PDF.
- Page « Conformité » : plan de conformité et score agrégé.

**Investissement et réseau**

- **6.6.2 Pitch deck personnalisé** : profil pitch, génération de contenu par agent, fichier PPTX de 11 diapositives rendu au téléchargement.
- **Matching Startup → offres de financement** (côté 6.6.1) : recommandations avec rang, niveau de pertinence et explication, marquage « intéressé », liste des offres intéressantes ; catalogue des offres.
- **7.7.1 Besoins scientifiques** : création, liste et modification.
- **7.7.2 Matching de chercheurs** avec explication de pertinence, marquage « intéressé » et liste des recommandations intéressantes (côté entrepreneur).

**Copilot** : conversations persistantes par projet, widget flottant et page dédiée, voir §5.

### 4.3 Chercheur

- **0.0.1** Création de compte ; **onboarding** obligatoire avant d'accéder au tableau de bord.
- **0.0.2 Extraction ou dépôt des travaux** : extraction automatique HAL/OpenAlex (à partir de l'identifiant ORCID) ou dépôt manuel de PDF analysé par LLM, en tâche de fond.
- **0.0.3 Consultation des travaux** (« Mes travaux »).
- **0.0.4 Configuration du profil** : ORCID, affiliation, domaines de recherche, résumés d'expertise et de travaux générés par LLM (suppression et régénération possibles).
- **Expertises passées** (« Mes expertises ») : page et API dédiées.

### 4.4 Investisseur

- **0.0.1** Création de compte ; **onboarding** (au moins la thèse ou l'email de contact).
- **0.0.2 Thèse d'investissement** et **0.0.3 consultation/modification du profil** : organisation, type d'investisseur, thèse, email de contact.
- **Offres de financement** : création, liste, détail et modification (« Mes offres »).
- **Matching Offre → startups** : startups recommandées par offre (rang, pertinence, explication, résumé de synthèse), marquage « intéressé », liste des startups intéressantes.

### 4.5 Administration (validation humaine du corpus)

Routes de validation pour textes juridiques, assurances sectorielles, référentiel JAL, guides d'annonce légale et guides administratifs ; **3 pages** frontend (textes juridiques, assurances sectorielles, guides administratifs). Accessibles à tout compte connecté (dette technique assumée : pas de rôle admin).

---

## 5. Copilot et agents IA

- **Orchestrateur** (`agents/orchestrator/`) : classe chaque message dans **5 domaines** et délègue à l'agent correspondant : conformité, réglementaire/administratif, contrats, matching (entrepreneur), matching (investisseur). Le contexte de page sert d'indice, sans forcer le domaine.
- **Vérification d'ancrage** (`grounding_verification_service`) : contrôle que la réponse s'appuie sur les passages réellement récupérés ; boucle ReAct partagée (`react_agent_runner`).
- **Agents** : administratif, conformité (RGPD, AI Act, HealthTech, FinTech, SecNumCloud, détection de secteur), contrats v1 et v2 (explication de clauses et d'articles du pacte et des statuts, avec garde-fous), pacte de fondateurs (copilot dédié), audit de documents, validation de génération de documents, matching (chercheurs, offres, startups), pitch deck.
- **Traitement de documents** (`agents/shared/document_processing/`) : VLM puis LLM d'extraction structurée, découpage d'un document en blocs, extraction de texte PDF.
- **Ingestion** : structuration, découpage et vectorisation des textes juridiques (RGPD, AI Act, MDR, SecNumCloud, assurances).

---

## 6. Base de connaissance et sources externes

Collecte à l'avance par scrapers ou API, validation humaine, puis vectorisation (`content_embeddings`).

| Corpus | Sources |
| --- | --- |
| Formes juridiques (SAS, SASU, SARL, EURL, 75 articles du Code de commerce) | Légifrance (API PISTE) |
| Pacte de fondateurs et statuts | Légifrance, Bpifrance, Bpifrance encyclopédie, Judilibre |
| Annonce légale | Légifrance, Service-Public, Economie.gouv, Bpifrance, référentiel JAL (actulegales.fr) |
| Assurances sectorielles (11 secteurs) | Légifrance, Bpifrance, CCI Paris IDF, France Assureurs |
| Guides administratifs (pré-dépôt, tarifs) | Guichet Unique |
| RGPD / AIPD | CNIL, Légifrance |
| AI Act | EUR-Lex (texte du règlement) |
| HealthTech | Règlement MDR 2017/745 |
| FinTech | Légifrance (Code monétaire et financier) |
| SecNumCloud | ANSSI |
| Noms et entreprises | INPI (marques), API Recherche d'Entreprises |

---

## 7. Décisions et dette technique connues

- **1.1.5** : pas de transmission automatique de l'annonce légale (publication payante, aucun accès API vérifiable), Wink rédige, l'entrepreneur dépose.
- **Module de formatage partagé** `backend/shared/utils/formatting.py` (montants, dates, siège social).
- **Corpus** : batch + validation humaine, jamais de génération réglementaire en direct ; secteur hors périmètre = repli explicite.
- **Dette technique assumée** : jetons dans `localStorage` ; pas de vérification d'email, ni de limitation de débit sur la connexion ; extraction en `BackgroundTasks` (perdue si le serveur redémarre) ; routes admin ouvertes à tout compte connecté ; budget Groq limité (voir `docs/probleme-groq-budget-agents-2026-09-27.md`).

---

## 8. Documents de référence (présents dans le dépôt)

- `docs/documentation-implementation.md` : journal de l'implémentation par service
- `docs/DECISIONS.md` : décisions techniques
- `docs/Wink_schema_I0_entrepreneur.md` : schéma de données de l'incrément 0
- `docs/recap-service-*.md`, `docs/Recap-service-1.1.5-Aannonce-legale.md`, `docs/recap-agent-contract-copilot.md` : récapitulatifs de services et d'agents
- `docs/audit_agent/` : spécification et progression de l'audit documentaire
- `Wink_architecture_fichiers.md` (Project Knowledge) : à mettre à jour, voir §3