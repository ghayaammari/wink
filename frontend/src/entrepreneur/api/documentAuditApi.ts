/**
 * Client HTTP pour `backend/entrepreneur/routes/document_audit_router.py` —
 * l'analyse des documents générés (service 1.1.17, phase 3).
 *
 * Mêmes conventions que `documentVaultApi.ts` : `accessToken` en premier
 * paramètre, `ApiError` pour les erreurs, aucune URL Cloudinary exposée.
 *
 * ## Le rapport se lit, il ne se résume pas
 *
 * Les types ci-dessous exposent `perimetre` ET `controles_non_effectues`. Ce
 * n'est pas de la redondance : sans le second champ, l'écran ne peut pas
 * distinguer « 0 anomalie » de « rien n'a été vérifié » — et cette confusion
 * s'appelle un **faux silence**, le seul mode de défaillance qu'un disclaimer
 * ne couvre pas.
 */
import { ApiError } from "../../shared/api/authApi"

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL

export type AuditStatut = "en_cours" | "termine" | "partiel" | "echec"
export type AuditGravite = "bloquant" | "important" | "mineur"
/** Les trois familles de contrôle : INT = le document contre lui-même, OBS = le document contre le
 *  projet (profil vivant), LEG = les obligations légales listées. */
export type AuditFamille = "INT" | "OBS" | "LEG"
export type PerimetreStatut = "effectue" | "sans_anomalie" | "avec_anomalies" | "non_effectue"

export interface AuditPerimetreEntry {
  code_controle: string
  libelle: string
  statut: PerimetreStatut
  nb_anomalies: number
  duree_ms: number
  detail: string | null
  /** Ce que ce contrôle n'a pas couvert, en langage simple (serveur) ; `null` = tout couvert. */
  limite?: string | null
  /** Parties du document introuvables dans le PDF, donc non vérifiées par ce contrôle (spec 1-P.2). */
  blocs_non_verifies?: string[]
}

/** Un bloc visé en plus de la cible principale (conflit INT-3). Même règle d'ouverture que `cible`. */
export interface AuditCible {
  cible_type: string
  cible: string | null
  cible_libelle: string | null
  est_ouvrable: boolean
}

/** Un passage en conflit avec un autre (INT-3), avec sa citation — calculé par le serveur. */
export interface AuditPreuve {
  libelle: string
  cible: string | null
  cible_type: string
  est_ouvrable: boolean
  citation: string | null
}

export interface AuditAnomalie {
  id: string
  code: string
  code_controle: string
  famille: AuditFamille
  gravite: AuditGravite
  message_court: string
  message: string
  cible_type: string
  cible: string | null
  cible_libelle: string | null
  est_ouvrable: boolean
  /** Autres blocs en conflit avec `cible` (INT-3). `null` quand il n'y en a pas. */
  cibles_additionnelles?: AuditCible[] | null
  champ: string | null
  valeur_actuelle: string | null
  /** Valeur actuelle du profil du projet, séparée de `valeur_actuelle` (famille OBS). */
  valeur_vivante?: string | null
  qui_intervient: string | null
  source: "code" | "llm" | "les_deux"
  confiance: "haute" | "moyenne" | "faible"
  incertitude: string | null
  notes: string[] | null
  /** Spec 4.B : « pourquoi c'est un problème », écrit en 2ᵉ temps. Absent ou `null`
   *  quand l'anomalie n'en a pas : `message` reste la seule source des faits. */
  explication?: string | null
  /** Règle qui a tranché la correction proposée, ou `null`. */
  regle_resolution?: string | null
  /** Base légale de l'obligation (famille LEG), texte tel que stocké. */
  base_legale?: string | null
  /** Texte explicatif d'une correction : jamais appliqué automatiquement (règle 10 de la spec). */
  correction_proposee?: string | null
  reformulation_proposee?: string | null
  /** Phrases construites côté serveur (même texte que le PDF) : jamais redemandées au modèle. */
  /** INT-3 : passages en conflit côte à côte ; `null` pour un contrôle à une seule cible. */
  preuves?: AuditPreuve[] | null
  /** Notes non rattachées à un passage (remplacent `notes` quand `preuves` existe). */
  notes_restantes?: string[] | null
  pourquoi_demande?: string | null
  que_faire?: string | null
  a_confirmer?: string | null
  statut: "ouvert" | "corrigee" | "signalee_fausse" | "ignoree"
  signalee_fausse_motif: string | null
}

/** Statut d'une étape de l'analyse. `termine` = l'étape a eu lieu, jamais « le document est bon ». */
export type EtapeStatut = "en_attente" | "en_cours" | "en_pause" | "termine" | "echec"

export interface AuditEtape {
  code: string
  libelle: string
  statut: EtapeStatut
  /** Compteurs réels (parties examinées / à examiner) ; `null` : pas de compteur, on n'invente pas de pourcentage. */
  fait: number | null
  total: number | null
  nb_anomalies: number | null
  debut: string | null
  fin: string | null
}

/** Résumé d'avancement. `total = 0` : progression inconnue (rapport antérieur à ce champ) → rien à afficher. */
export interface AuditProgression {
  terminees: number
  total: number
  etape_en_cours: string | null
}

export interface AuditReport {
  id: string
  document_version_id: string
  document_type: string
  /** Nom du fichier analysé (coffre-fort) ; absent ou `null` si inconnu. */
  document_nom?: string | null
  statut: AuditStatut
  analyse_le: string
  duree_ms: number | null
  perimetre: AuditPerimetreEntry[]
  compteurs: { bloquant?: number; important?: number; mineur?: number; total?: number }
  message_statut: string | null
  controles_non_effectues: AuditPerimetreEntry[]
  anomalies: AuditAnomalie[]
  /** Avancement étape par étape ; absent ou vide pour un rapport écrit avant ce champ. */
  etapes?: AuditEtape[]
  progression?: AuditProgression
  en_pause_jusqua?: string | null
  /** Phrase du serveur quand toutes les clés du modèle sont en pause ; `null` sinon. */
  message_pause?: string | null
}

export interface AuditHistorique {
  id: string
  document_version_id: string
  document_type: string
  statut: AuditStatut
  analyse_le: string
  compteurs: { bloquant?: number; important?: number; mineur?: number; total?: number }
  progression?: AuditProgression
}

/** La dernière analyse d'un document, résumée (coffre-fort). Un document jamais analysé n'en a pas. */
export interface AuditDernier {
  document_id: string
  audit_id: string
  statut: AuditStatut
  analyse_le: string
  nb_points: number
  progression: AuditProgression
}

export interface AuditLancement {
  id: string
  document_version_id: string
  statut: AuditStatut
}

async function extractErrorDetail(response: globalThis.Response): Promise<string> {
  let detail = response.statusText
  try {
    const body = await response.json()
    detail = body.detail ?? detail
  } catch {
    // Réponse sans corps JSON exploitable — on garde statusText.
  }
  return detail
}

async function request<T>(accessToken: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${accessToken}`,
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  })

  if (!response.ok) {
    throw new ApiError(response.status, await extractErrorDetail(response))
  }
  return (await response.json()) as T
}

/** 404 = « pas encore analysé ». Distinct de « analysé et sans anomalie ». */
export class AuditNotFoundError extends Error {}

export async function getDocumentAudit(
  accessToken: string,
  projectId: string,
  documentId: string,
): Promise<AuditReport | null> {
  const path = `/projects/${projectId}/documents/${documentId}/audit`
  try {
    return await request<AuditReport>(accessToken, path)
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null
    throw err
  }
}

export async function launchDocumentAudit(
  accessToken: string,
  projectId: string,
  documentId: string,
): Promise<AuditLancement> {
  return request<AuditLancement>(
    accessToken,
    `/projects/${projectId}/documents/${documentId}/audit`,
    { method: "POST" },
  )
}

export async function getDocumentAuditHistory(
  accessToken: string,
  projectId: string,
  documentId: string,
): Promise<AuditHistorique[]> {
  return request<AuditHistorique[]>(
    accessToken,
    `/projects/${projectId}/documents/${documentId}/audit/reports`,
  )
}

/** Les types de document couverts par l'audit.
 *
 *  Le coffre-fort s'en sert pour n'afficher le bouton « Analyser » que là où il
 *  mène quelque part. La liste vient du moteur (`CONTROLES_PAR_DOCUMENT`), pas
 *  d'une constante frontend : dupliquer cette décision la ferait dériver au
 *  premier contrôle ajouté ou retiré. */
/** La dernière analyse de chaque document du projet, en une requête (pas une par document). */
export async function getLatestAudits(accessToken: string, projectId: string): Promise<AuditDernier[]> {
  return request<AuditDernier[]>(accessToken, `/projects/${projectId}/audit/latest`)
}

export async function getAuditableDocumentTypes(accessToken: string): Promise<string[]> {
  return request<string[]>(accessToken, `/projects/audit/document-types`)
}

/** Une analyse précise, par son identifiant. Une version de document peut en avoir plusieurs. */
export async function getDocumentAuditReport(
  accessToken: string,
  projectId: string,
  documentId: string,
  auditId: string,
): Promise<AuditReport | null> {
  const path = `/projects/${projectId}/documents/${documentId}/audit/reports/${auditId}`
  try {
    return await request<AuditReport>(accessToken, path)
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null
    throw err
  }
}

/** « Signaler une erreur » (garde-fou 4). Ne supprime rien : l'anomalie reste dans le rapport,
 *  marquée `signalee_fausse`. Renvoie l'anomalie à jour. Le motif est facultatif. */
export async function reportAuditAnomalyFalse(
  accessToken: string,
  projectId: string,
  documentId: string,
  anomalieId: string,
  motif: string | null,
): Promise<AuditAnomalie> {
  return request<AuditAnomalie>(
    accessToken,
    `/projects/${projectId}/documents/${documentId}/audit/anomalies/${anomalieId}/signalement`,
    { method: "POST", body: JSON.stringify({ motif }) },
  )
}

/** Retire un signalement fait par erreur : l'anomalie redevient `ouvert`. Renvoie l'anomalie à jour. */
export async function cancelAuditAnomalyReport(
  accessToken: string,
  projectId: string,
  documentId: string,
  anomalieId: string,
): Promise<AuditAnomalie> {
  return request<AuditAnomalie>(
    accessToken,
    `/projects/${projectId}/documents/${documentId}/audit/anomalies/${anomalieId}/signalement`,
    { method: "DELETE" },
  )
}

/** Le rapport d'UNE version en PDF (celle que l'écran affiche, pas forcément la courante).
 *  Fetch authentifié puis Blob : un lien `<a href>` ne peut pas porter le header `Authorization`
 *  (même schéma que `documentVaultApi.ts`). */
export async function downloadAuditPdf(
  accessToken: string,
  projectId: string,
  documentId: string,
  auditId: string,
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(
    `${API_BASE_URL}/projects/${projectId}/documents/${documentId}/audit/reports/${auditId}/pdf`,
    { headers: { Authorization: `Bearer ${accessToken}` } },
  )
  if (!response.ok) {
    throw new ApiError(response.status, await extractErrorDetail(response))
  }
  const disposition = response.headers.get("Content-Disposition") ?? ""
  const match = /filename="?([^"]+)"?/.exec(disposition)
  return { blob: await response.blob(), filename: match ? match[1] : "analyse-document.pdf" }
}
