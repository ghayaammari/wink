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
export type PerimetreStatut = "effectue" | "sans_anomalie" | "avec_anomalies" | "non_effectue"

export interface AuditPerimetreEntry {
  code_controle: string
  libelle: string
  statut: PerimetreStatut
  nb_anomalies: number
  duree_ms: number
  detail: string | null
}

export interface AuditAnomalie {
  id: string
  code: string
  code_controle: string
  gravite: AuditGravite
  message_court: string
  message: string
  cible_type: string
  cible: string | null
  cible_libelle: string | null
  est_ouvrable: boolean
  champ: string | null
  valeur_actuelle: string | null
  qui_intervient: string | null
  source: "code" | "llm" | "les_deux"
  confiance: "haute" | "moyenne" | "faible"
  incertitude: string | null
  notes: string[] | null
  statut: "ouvert" | "corrigee" | "signalee_fausse" | "ignoree"
  signalee_fausse_motif: string | null
}

export interface AuditReport {
  id: string
  document_version_id: string
  document_type: string
  statut: AuditStatut
  analyse_le: string
  duree_ms: number | null
  perimetre: AuditPerimetreEntry[]
  compteurs: { bloquant?: number; important?: number; mineur?: number; total?: number }
  message_statut: string | null
  controles_non_effectues: AuditPerimetreEntry[]
  anomalies: AuditAnomalie[]
}

export interface AuditHistorique {
  id: string
  document_version_id: string
  document_type: string
  statut: AuditStatut
  analyse_le: string
  compteurs: { bloquant?: number; important?: number; mineur?: number; total?: number }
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
    `/projects/${projectId}/documents/${documentId}/audit/versions`,
  )
}

/** Les types de document couverts par l'audit.
 *
 *  Le coffre-fort s'en sert pour n'afficher le bouton « Analyser » que là où il
 *  mène quelque part. La liste vient du moteur (`CONTROLES_PAR_DOCUMENT`), pas
 *  d'une constante frontend : dupliquer cette décision la ferait dériver au
 *  premier contrôle ajouté ou retiré. */
export async function getAuditableDocumentTypes(accessToken: string): Promise<string[]> {
  return request<string[]>(accessToken, `/projects/audit/document-types`)
}

export async function getDocumentAuditVersion(
  accessToken: string,
  projectId: string,
  documentId: string,
  versionId: string,
): Promise<AuditReport | null> {
  const path = `/projects/${projectId}/documents/${documentId}/audit/versions/${versionId}`
  try {
    return await request<AuditReport>(accessToken, path)
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null
    throw err
  }
}
