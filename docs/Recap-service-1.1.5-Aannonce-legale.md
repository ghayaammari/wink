# Récap — Service 1.1.5, Génération de l'annonce légale (SAS, v1)

*Spec rédigée le 24/09/2026 ; **backend implémenté le 25/09/2026**, **page frontend (rédaction + journaux recommandés) le 25/09/2026**. Décision de périmètre tracée dans `docs/DECISIONS.md`.*

## 1. Besoin

**Service 1.1.5 — Génération et transmission automatisées de l'annonce légale** (EPIC-01, I1).
User story : *en tant que fondateur, je veux que mon annonce légale soit générée et publiée automatiquement, pour ne pas chercher un JAL moi-même.*

## 2. Périmètre v1 (écart assumé au cahier des charges)

| Dans le périmètre | Hors périmètre (pourquoi) |
|---|---|
| Rédaction du texte (R210-4), modèle fixe, sans LLM | Transmission au JAL : publication **payante** (forfait fixé par arrêté, 199 € HT pour une SAS en métropole en 2026), aucune voie gratuite |
| Relecture / correction / validation par l'entrepreneur | Récupération automatique de l'attestation |
| Liste des JAL/SPEL habilités du département du siège | Pappers : rédige lui-même depuis son formulaire ; API non vérifiable |
| Dépôt de l'attestation par l'entrepreneur | Annonces de modification, SARL, capital variable, commissaire aux comptes |
| Données du copilot (articles R210-x, guides officiels, référentiel JAL) | — |

Le JAL est un *journal* (support). L'annonce est un texte court, sans clauses, dont le contenu est imposé par l'art. R210-4.

## 3. Scénario

1. **Pré-validation** (`{code, message, page}`, même format que les statuts) → bloque si données manquantes.
2. **Génération** → statut `genere`.
3. **Relecture** : correction du texte possible (aussi après validation : repasse en `genere`), puis **validation** → `valide_utilisateur`.
4. **Liste des JAL** du département du siège + lien officiel Service-Public (R44934) en filet.
5. Publication **hors de Wink**.
6. **Dépôt de l'attestation** (PDF/PNG/JPEG ≤ 10 Mo, journal, date) → `documents` (`attestation_annonce_legale`), statut `attestation_deposee` (verrouillé). Visible aussi dans le coffre-fort (1.1.17).

## 4. Données : sources

| Mention | Source |
|---|---|
| Acte « Par acte SSP du … à … » | `lieu_signature`/`date_signature` de la **version finalisée des statuts** (`document_generation_variable_values`) — pas les colonnes `*_signature_statuts` (sans usage) |
| Dénomination, sigle, capital, objet, durée, greffe | `project_legal_profiles` |
| Forme | « SAS » → « société par actions simplifiée » (+ « unipersonnelle » si 1 associé) |
| Siège / département | `registered_address` (formaté) ; département via `code_postal` |
| Président (+ DG) | `company_officers` (même source que les statuts) ; identité dans `project_associates` si associé |
| Admission aux assemblées | phrase constante **fidèle à l'Art. 28** (participer directement ou par mandataire). « Une action = une voix » volontairement **non ajouté** : les statuts ne l'écrivent pas → à confirmer juridiquement |
| Agrément | réponses de la session statuts : `agrement` inclus → agrément de la collectivité des associés (+ `exceptions_agrement`) ; sinon `transmission_actions` : `cession_actions_libre` → « librement cessibles », `cession_actions_restrictions` → « pas de clause d'agrément » |

## 5. Règles

- **Pré-requis bloquants** : statuts finalisés (session `statuts` avec `document_genere_id`) ; forme « SAS » ; dénomination, objet, durée, capital, greffe, siège ; code postal valide ; lieu/date de signature ; modalité de cession ; Président avec nom + adresse (et DG s'il existe).
- **Avertissements (option 2)** : données modifiées après la finalisation des statuts ; données modifiées après la génération de l'annonce ; objet social > 400 caractères (« indiqué sommairement »).
- Régénérer **écrase** les corrections (confirmation dans la page). Rien n'est modifiable après `attestation_deposee`.

## 6. Fichiers créés / modifiés

### Backend (25/09/2026)

**Partagé**
- `backend/shared/utils/formatting.py` — `formater_montant`, `formater_siege_social`, `formater_date` (décision utilisateur : `shared/utils`). `document_renderer_base.py` et `document_generation_service.py` réimportent d'ici (mêmes noms, aucun appelant changé).
- `backend/shared/utils/departements.py` — 101 départements, code postal → code (Corse 2A/2B, DOM), nom → code.

**Service 1.1.5**
- `entrepreneur/models/legal_announcement.py` (+ `__init__`), `entrepreneur/models/document.py` (type `attestation_annonce_legale`)
- `entrepreneur/services/legal_announcement_text_builder.py` — fonction pure données → texte
- `entrepreneur/services/legal_announcement_prevalidation.py` — fonctions pures (problèmes + avertissements)
- `entrepreneur/services/legal_announcement_service.py` — lecture, cycle de statut, JAL, attestation
- `entrepreneur/schemas/legal_announcement_schemas.py`, `entrepreneur/routes/legal_announcement_router.py`, `main.py`
- Migration `b8e1f3a5c7d9_create_annonce_legale_tables.py` (après `e7b2d4f6a8c1`)

**Endpoints**
- `GET /projects/{id}/legal-announcement` (état : annonce, `pret_a_generer`, problèmes, avertissements, département)
- `POST …/generate` · `PATCH …` (texte) · `POST …/validate`
- `GET …/journals` · `POST …/attestation` (multipart : `file`, `journal_utilise`, `date_publication`)
- Codes : 404 introuvable, 403, 409 statut, 422 pré-validation (`{message, problemes}`), 503 Cloudinary.

**Collecte pour le copilot**
- Articles de loi : `scrapers/legifrance/articles_annonce_legale.py` + `scripts/collect_legal_texts_annonce_legale.py` → `legal_texts` (domaine `annonce_legale`), puis dashboard existant `/admin/legal-texts` + `chunk_and_embed_legal_texts` (inchangé).
- Guides officiels : `scrapers/shared/guide_page.py`, `scrapers/service_public/`, `scrapers/economie_gouv/`, `scrapers/bpifrance/pages_annonce_legale.py` → table `legal_announcement_guides` (service, script de collecte, `chunk_and_embed_legal_announcement_guides.py` en `par_alinea`, route de validation).
- Référentiel JAL : `scrapers/jal_reference/actulegales_client.py` (registre national actulegales.fr, pages A→Z) → `jal_reference` (service, `scripts/collect_jal_reference.py`, route de validation). Pas d'embedding : le copilot doit interroger cette table par requête exacte (« journaux du 75 »), jamais par similarité.

### Frontend (25/09/2026) — une seule page : rédaction + recommandation

Route `/entrepreneur/mon-projet/annonce-legale`, entrée « Annonce légale » dans le menu Mon projet (après Statuts).

| Fichier | Rôle |
|---|---|
| `entrepreneur/api/legalAnnouncementApi.ts` | Client HTTP ; `AnnoncePrevalidationError` garde la liste `problemes` d'un 422 (au lieu d'un message aplati) ; multipart sans `Content-Type` forcé |
| `entrepreneur/pages/LegalAnnouncementPage.tsx` | Orchestration : 2 appels indépendants (`Promise.allSettled` : la liste des journaux en panne n'empêche pas de rédiger) ; rechargement de l'état serveur après chaque action |
| `components/annonceLegale/AnnonceProgression.tsx` | Frise : Rédiger → Valider → Publier → Déposer l'attestation |
| `components/annonceLegale/AnnonceProblemesList.tsx` | Problèmes bloquants (ambre) et avertissements (orange), regroupés par page, « Compléter → » |
| `components/annonceLegale/annoncePages.ts` | Pages de correction = `PAGES_PROJET` des statuts (source unique) + Statuts |
| `components/annonceLegale/AnnonceRedactionCard.tsx` | Rédiger / relire (textarea) / « Enregistrer et valider » / « Modifier » après validation / Copier / Régénérer avec confirmation dans la carte |
| `components/annonceLegale/JournauxRecommandesCard.tsx` | Colonne droite (collante) : SPEL puis papier du département, lien « Voir ↗ », rappel « forfait identique partout, choix libre », lien officiel toujours présent ; mise en avant quand le texte est validé ; états vides (pas de code postal / département pas encore couvert) |
| `components/annonceLegale/AttestationDepotCard.tsx` | Fichier + journal (suggestions = journaux recommandés) + date (pas dans le futur) ; contrôles client identiques au backend ; résumé + lien coffre-fort une fois déposée |

Modifiés : `App.tsx` (route + menu), `documentVaultApi.ts` + `DocumentVaultPage.tsx` (libellé « Attestation de parution »), `roadmap/StepDetailPopup.tsx` (nœud `e9b_annonce_legale` → bouton « Rédiger l'annonce légale »).

## 7. Vérifications faites

- Backend : pyflakes OK ; application complète importée, 9 nouvelles routes présentes, `configure_mappers()` OK ; générateur testé (SAS + agrément + DG personne morale ; SASU cession libre ; refus données incomplètes) ; `_lire` → pré-validation → texte testé avec une fausse session DB ; codes de clause vérifiés dans le clausier.
- Frontend : `tsc --noEmit` sans nouvelle erreur (les 4 erreurs préexistantes de `ProjectPublicProfilePage.tsx` / `ResearcherProfileDetailsPage.tsx` restent).
- **Pas fait** : migration réelle, appels API réels, collectes réelles, rendu visuel de la page (node_modules Windows, API non joignable depuis l'environnement de dev), eslint.

## 8. À faire côté utilisateur

1. `alembic upgrade head` (migration `b8e1f3a5c7d9`).
2. `python -m backend.shared.knowledge_base.scripts.collect_legal_texts_annonce_legale` — ⚠️ LEGISCTA non vérifiés par un vrai appel.
3. `python -m backend.shared.knowledge_base.scripts.collect_legal_announcement_guides`
4. `python -m backend.shared.knowledge_base.scripts.collect_jal_reference` — ⚠️ parseur écrit sans voir le HTML brut : il échoue bruyamment si rien n'est extrait ; les noms de départements non reconnus sont listés.
5. Valider (dashboards), puis `chunk_and_embed_legal_texts` et `chunk_and_embed_legal_announcement_guides`.
6. Tester la page : statuts finalisés → Annonce légale → Rédiger → corriger → valider → journaux → déposer une attestation.

## 9. Dette / points ouverts

- **Pages de validation frontend** (JAL, guides) : pas faites — les routes backend existent ; en attendant, validation possible via Swagger.
- `UNIQUE(project_id)` sur `legal_announcements` : à revoir pour les annonces de modification.
- Suppression d'un associé/dirigeant après les statuts : non détectée par l'avertissement (aucun `updated_at` restant).
- `jal_reference.lien_site` = fiche du journal sur le registre (le vrai site du journal n'est pas extrait).
- `type_support` papier/SPEL : heuristique (nom de domaine = SPEL), corrigeable à la validation.
- Pas de remplacement d'attestation une fois déposée (erreur de fichier = intervention manuelle).
- Pas de rôle admin pour les dashboards de validation (même dette que les autres).
- Mention « une action = une voix » : à confirmer juridiquement avant de l'ajouter.
- Pages de guides : à enrichir (tarifs détaillés, attestation) après la première collecte.
- Montant du forfait non affiché dans la page (volontaire : il change chaque année) — pourrait venir d'une table `tarifs_reglementes` plus tard.