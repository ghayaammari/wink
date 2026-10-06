import { useEffect, useState } from "react"
import { Link, useOutletContext } from "react-router-dom"
import { ApiError } from "../../shared/api/authApi"
import LoadingSpinner from "../../shared/components/LoadingSpinner"
import { useAuth } from "../../shared/context/AuthContext"
import {
  downloadDocument,
  downloadDocumentVersion,
  getDocumentVersions,
  getProjectDocuments,
  type DocumentType,
  type DocumentVaultItemRead,
  type DocumentVersionRead,
} from "../api/documentVaultApi"
import DocumentPreviewModal from "../components/DocumentPreviewModal"
import DocumentGroupeRepliable from "../components/documentVault/DocumentGroupeRepliable"
import { getAuditableDocumentTypes, getLatestAudits, type AuditDernier } from "../api/documentAuditApi"
import AuditBoutonAnalyse from "../components/documentAudit/AuditBoutonAnalyse"
import { triggerBlobDownload } from "../utils/blobDownload"
import type { MyProjectOutletContext } from "./MyProjectLayout"

// Reflète document_schemas.DocumentType côté backend (CHECK constraint sur
// `documents.document_type`). CORRIGÉ (25/09/2026) : "pacte_fondateurs" et
// "statuts" existent déjà en base depuis la migration d2e3f4a5b6c7 (voir
// Document côté backend) mais manquaient ici depuis 1.1.13 — un document
// généré s'affichait avec son nom technique brut (`pacte_fondateurs`) au
// lieu d'un libellé, `DOCUMENT_TYPE_LABEL[documentType] ?? documentType` ne
// retombant sur le fallback brut que par accident. Les futurs services
// (1.1.9 "kbis"...) ajouteront chacun leur propre valeur à ce moment-là, pas
// ici (voir docs/plan-implementation-groupe4.md, section 1.1.17).
const DOCUMENT_TYPE_LABEL: Record<DocumentType, string> = {
  entrepreneur_idea: "Présentation du projet",
  other: "Autre",
  pacte_fondateurs: "Pacte de fondateurs",
  statuts: "Statuts de la société",
  attestation_annonce_legale: "Attestation de parution (annonce légale)",
}

// Raccourcis vers les services de rédaction interactive (1.1.13 pacte,
// 1.1.4 statuts) — le coffre-fort est l'endroit où l'entrepreneur regarde
// ses documents et remarque qu'il en manque un ; la sidebar ("Mon projet" >
// "Pacte de fondateurs"/"Statuts") reste l'entrée principale pour y revenir,
// ces boutons ne sont qu'un raccourci contextuel en plus, pas un
// remplacement. Tableau plutôt que 2 composants séparés (AJOUT statuts,
// 25/09/2026) : les 2 boutons partagent exactement le même rendu, un 3e
// document généré interactivement réutilisera cette même liste.
const DOCUMENT_GENERATION_SHORTCUTS: { route: string; label: string }[] = [
  { route: "/entrepreneur/mon-projet/pacte-fondateurs-v2", label: "Rédiger le pacte de fondateurs" },
  { route: "/entrepreneur/mon-projet/statuts", label: "Rédiger les statuts" },
]

function DocumentGenerationShortcuts() {
  return (
    <div className="flex flex-wrap gap-2">
      {DOCUMENT_GENERATION_SHORTCUTS.map((shortcut) => (
        <Link
          key={shortcut.route}
          to={shortcut.route}
          className="shrink-0 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
        >
          {shortcut.label}
        </Link>
      ))}
    </div>
  )
}

function formatFileSize(bytes: number | null): string {
  if (bytes === null) return "—"
  if (bytes < 1024) return `${bytes} o`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} Ko`
  return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("fr-FR", { day: "2-digit", month: "long", year: "numeric" })
}

// Documents générés par Wink : plusieurs fichiers portent le même nom, seule la date de génération les
// distingue. On l'écrit « Version du … à HH:MM » (l'heure sépare deux générations du même jour).
// Les autres types (fichiers déposés) gardent la date seule.
const GENERATED_TYPES: DocumentType[] = ["pacte_fondateurs", "statuts"]

function formatVersionLabel(doc: { document_type: DocumentType; created_at: string }): string {
  if (!GENERATED_TYPES.includes(doc.document_type)) return formatDate(doc.created_at)
  const heure = new Date(doc.created_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })
  return `Version du ${formatDate(doc.created_at)} à ${heure}`
}

// Icônes en ligne, même convention que StepDetailPopup.tsx (viewBox 0 0 24 24,
// strokeWidth={2}, `className` reçu du parent) — pas de librairie d'icônes
// installée dans le projet, inutile d'en ajouter une pour 3 pictogrammes.
function FileIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className={className}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M14 3v5h5" />
    </svg>
  )
}

function DownloadIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className={className}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v12" />
      <path strokeLinecap="round" strokeLinejoin="round" d="m7 10 5 5 5-5" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M5 19h14" />
    </svg>
  )
}

/** Icône du bouton d'analyse : un bouclier. Distincte de l'aperçu et du
 *  téléchargement, qui sont les deux autres actions de la ligne. */
function ShieldIcon({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      aria-hidden="true"
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M10 2.5 4 4.8v4.4c0 3.6 2.4 6.9 6 8.3 3.6-1.4 6-4.7 6-8.3V4.8L10 2.5Z"
      />
    </svg>
  )
}

function ChevronIcon({ className }: { className?: string }) {  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className={className}>
      <path strokeLinecap="round" strokeLinejoin="round" d="m6 9 6 6 6-6" />
    </svg>
  )
}

/**
 * Service 1.1.17 — Coffre-fort documentaire (Groupe 4). Vue de consultation
 * pure côté lecture (`GET /projects/{id}/documents`) ; le téléchargement
 * passe par une route backend authentifiée distincte plutôt qu'une URL
 * Cloudinary exposée telle quelle — voir document_vault_service.py pour
 * pourquoi (le flag Cloudinary `fl_attachment` testé initialement échoue en
 * 400 sur ce compte).
 *
 * Groupée par `document_type` plutôt qu'une liste plate — un entrepreneur
 * avec plusieurs types de documents doit pouvoir distinguer d'un coup d'œil
 * leur origine, même si un seul type existe réellement en base pour
 * l'instant (voir docs/plan-implementation-groupe4.md).
 *
 * Historique des versions : accordéon simple (un seul document ouvert à la
 * fois), chargé à la demande au premier clic sur le contrôle "N versions"
 * plutôt que préchargé pour tous les documents — évite un appel réseau par
 * document dès l'arrivée sur la page alors que la plupart ne seront jamais
 * ouverts. Ce contrôle est masqué quand `version_count <= 1` (rien à
 * comparer) — voir `DocumentVaultItemRead.version_count` côté backend.
 * Contrepartie assumée : rouvrir un document déjà consulté refait l'appel
 * plutôt que de garder un cache — vue peu fréquentée, pas la peine d'ajouter
 * cette complexité pour l'instant.
 *
 * Clic sur le nom d'un document : ouvre son aperçu dans une popup
 * (DocumentPreviewModal.tsx) plutôt que de le télécharger directement — le
 * bouton de téléchargement reste une action séparée à côté. Popup plutôt
 * qu'un panneau latéral : l'app a déjà un composant Modal partagé
 * (shared/components/Modal.tsx, réutilisé ici) mais aucun pattern de panneau
 * latéral existant — cohérent avec l'architecture actuelle plutôt que
 * d'introduire un second paradigme d'UI pour ce seul cas.
 *
 * `project` vient de MyProjectLayout (route parente, voir ce fichier) — pas
 * de second GET /projects/me ici.
 */
export default function DocumentVaultPage() {
  const { accessToken } = useAuth()
  const { project } = useOutletContext<MyProjectOutletContext>()
  const [documents, setDocuments] = useState<DocumentVaultItemRead[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Id du document en cours de téléchargement (version courante) — désactive
  // juste son bouton le temps du fetch.
  const [downloadingId, setDownloadingId] = useState<string | null>(null)

  // Accordéon historique : un seul document ouvert à la fois.
  const [expandedDocId, setExpandedDocId] = useState<string | null>(null)
  const [versions, setVersions] = useState<DocumentVersionRead[]>([])
  const [versionsLoading, setVersionsLoading] = useState(false)
  const [versionsError, setVersionsError] = useState<string | null>(null)
  const [downloadingVersionId, setDownloadingVersionId] = useState<string | null>(null)

  // Document dont l'aperçu est ouvert en popup — null quand la popup est fermée.
  const [previewDoc, setPreviewDoc] = useState<DocumentVaultItemRead | null>(null)

  // Types que l'audit couvre, venus du moteur. Tant qu'on ne sait pas, on
  // n'affiche aucun bouton : proposer « Analyser » sur un type sans contrôle
  // mènerait à un « aucun contrôle défini », ce qui est un cul-de-sac et pas
  // une information.
  const [typesAnalysables, setTypesAnalysables] = useState<string[] | null>(null)

  useEffect(() => {
    if (!accessToken) return
    getAuditableDocumentTypes(accessToken)
      .then(setTypesAnalysables)
      // En cas d'échec, aucun bouton : mieux vaut l'absence de l'action qu'une
      // action qui mène à une page d'explication.
      .catch(() => setTypesAnalysables([]))
  }, [accessToken])

  // Dernière analyse de chaque document (une requête pour toute la liste, pas une par document).
  // Sert au libellé du bouton : « Analyser » / « Analyse en cours · n/5 » / « Voir l'analyse ».
  const [dernieres, setDernieres] = useState<Record<string, AuditDernier>>({})
  // +1 à chaque lecture terminée, réussie ou non : c'est ce qui cadence la relecture ci-dessous.
  const [lectures, setLectures] = useState(0)
  const uneAnalyseEnCours = Object.values(dernieres).some((d) => d.statut === "en_cours")

  // Échec de lecture : on garde ce qui était affiché (un bouton périmé vaut mieux qu'un bouton qui disparaît).
  const lireDernieres = () =>
    getLatestAudits(accessToken ?? "", project.id)
      .then((liste) => setDernieres(Object.fromEntries(liste.map((d) => [d.document_id, d]))))
      .catch(() => undefined)
      .finally(() => setLectures((n) => n + 1))

  useEffect(() => {
    if (!accessToken) return
    void lireDernieres()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- lireDernieres est recréée à chaque rendu
  }, [accessToken, project.id])

  // Tant qu'une analyse tourne : relecture toutes les 4 s pour que « n/5 » avance, puis passe à
  // « Voir l'analyse ». Rien ne tourne si aucune analyse n'est en cours ; onglet masqué, on attend son retour.
  useEffect(() => {
    if (!accessToken || !uneAnalyseEnCours) return
    let minuteur: number | undefined
    const auRetour = () => {
      if (!document.hidden) void lireDernieres()
    }
    if (document.hidden) document.addEventListener("visibilitychange", auRetour, { once: true })
    else minuteur = window.setTimeout(() => void lireDernieres(), 4000)
    return () => {
      window.clearTimeout(minuteur)
      document.removeEventListener("visibilitychange", auRetour)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- lireDernieres est recréée à chaque rendu
  }, [accessToken, project.id, uneAnalyseEnCours, lectures])

  useEffect(() => {
    if (!accessToken) return
    setIsLoading(true)
    getProjectDocuments(accessToken, project.id)
      .then(setDocuments)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Impossible de charger tes documents."))
      .finally(() => setIsLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- ne doit tourner qu'au montage
  }, [accessToken, project.id])

  async function handleDownload(doc: DocumentVaultItemRead) {
    if (!accessToken || !doc.original_filename) return
    setError(null)
    setDownloadingId(doc.id)
    try {
      const { blob, filename } = await downloadDocument(accessToken, project.id, doc.id)
      triggerBlobDownload(blob, doc.original_filename ?? filename)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Impossible de télécharger ce document.")
    } finally {
      setDownloadingId(null)
    }
  }

  async function handleToggleHistory(documentId: string) {
    if (expandedDocId === documentId) {
      setExpandedDocId(null)
      return
    }

    setExpandedDocId(documentId)
    setVersions([])
    setVersionsError(null)

    if (!accessToken) return
    setVersionsLoading(true)
    try {
      setVersions(await getDocumentVersions(accessToken, project.id, documentId))
    } catch (err) {
      setVersionsError(err instanceof ApiError ? err.message : "Impossible de charger l'historique.")
    } finally {
      setVersionsLoading(false)
    }
  }

  async function handleDownloadVersion(documentId: string, version: DocumentVersionRead) {
    if (!accessToken) return
    setVersionsError(null)
    setDownloadingVersionId(version.id)
    try {
      const { blob, filename } = await downloadDocumentVersion(accessToken, project.id, documentId, version.id)
      triggerBlobDownload(blob, version.original_filename ?? filename)
    } catch (err) {
      setVersionsError(err instanceof ApiError ? err.message : "Impossible de télécharger cette version.")
    } finally {
      setDownloadingVersionId(null)
    }
  }

  if (isLoading) return <LoadingSpinner />

  if (documents.length === 0) {
    return (
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-semibold text-gray-900">Coffre-fort documentaire</h1>
          <DocumentGenerationShortcuts />
        </div>
        <p className="text-sm text-gray-500">Aucun document pour l'instant.</p>
      </div>
    )
  }

  const groupes = Array.from(new Set(documents.map((doc) => doc.document_type)))

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-gray-900">Coffre-fort documentaire</h1>
        <DocumentGenerationShortcuts />
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}

      {groupes.map((documentType) => (
        <div key={documentType} className="flex flex-col gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-400">
            {DOCUMENT_TYPE_LABEL[documentType] ?? documentType}
          </h2>
          <div className="flex flex-col gap-2">
            <DocumentGroupeRepliable
              documents={documents.filter((doc) => doc.document_type === documentType)}
              masqueurAttire={(doc) => dernieres[doc.id]?.statut === "en_cours"}
              renderDocument={(doc) => {
                const isExpanded = expandedDocId === doc.id
                const hasHistory = doc.version_count > 1

                return (
                  <div key={doc.id} className="rounded-lg border border-gray-200 bg-white">
                    <div className="flex flex-wrap items-center gap-3 p-3">
                      <button
                        type="button"
                        onClick={() => doc.original_filename && setPreviewDoc(doc)}
                        disabled={!doc.original_filename}
                        title={doc.original_filename ? "Aperçu" : undefined}
                        className={`group flex min-w-[140px] flex-1 items-center gap-3 text-left ${
                          doc.original_filename ? "" : "cursor-not-allowed opacity-50"
                        }`}
                      >
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                          <FileIcon className="h-[18px] w-[18px]" />
                        </span>

                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-gray-900 group-hover:text-indigo-600">
                            {doc.original_filename ?? "Sans nom"}
                          </span>
                          <span className="flex items-center gap-1.5 text-xs text-gray-400">
                            <span>{formatFileSize(doc.size_bytes)}</span>
                            <span>·</span>
                            <span>{formatVersionLabel(doc)}</span>
                            {downloadingId === doc.id && <span className="text-gray-500">Téléchargement…</span>}
                          </span>
                        </span>
                      </button>

                      <div className="flex shrink-0 items-center gap-2">
                        {typesAnalysables?.includes(doc.document_type) && (
                          <AuditBoutonAnalyse
                            documentId={doc.id}
                            dernier={dernieres[doc.id]}
                            icone={<ShieldIcon className="h-4 w-4" />}
                          />
                        )}

                        <button
                          type="button"
                          onClick={() => handleDownload(doc)}
                          disabled={!doc.original_filename || downloadingId === doc.id}
                          title="Télécharger"
                          className="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 text-gray-500 transition hover:border-indigo-300 hover:text-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <DownloadIcon className="h-4 w-4" />
                        </button>

                        {hasHistory && (
                          <button
                            type="button"
                            onClick={() => handleToggleHistory(doc.id)}
                            aria-expanded={isExpanded}
                            className={`flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition ${
                              isExpanded
                                ? "border-indigo-300 bg-indigo-50 text-indigo-600"
                                : "border-gray-200 text-gray-500 hover:border-gray-300 hover:text-gray-700"
                            }`}
                          >
                            <ChevronIcon className={`h-3.5 w-3.5 transition-transform ${isExpanded ? "rotate-180" : ""}`} />
                            <span>{doc.version_count} versions</span>
                          </button>
                        )}
                      </div>
                    </div>

                    {hasHistory && isExpanded && (
                      <div className="border-t border-gray-100 py-3 pl-[52px] pr-3">
                        {versionsLoading && <p className="text-xs text-gray-400">Chargement…</p>}
                        {versionsError && <p className="text-xs text-red-600">{versionsError}</p>}

                        {!versionsLoading && !versionsError && (
                          <div className="flex flex-col">
                            {versions.map((version, index) => (
                              <div key={version.id} className="flex gap-3">
                                <div className="flex w-[11px] shrink-0 flex-col items-center">
                                  <span
                                    className={`h-[11px] w-[11px] shrink-0 rounded-full ${
                                      version.is_current ? "bg-amber-400" : "bg-gray-300"
                                    }`}
                                  />
                                  {index !== versions.length - 1 && <span className="mt-1 w-px flex-1 bg-gray-200" />}
                                </div>

                                <div className="flex min-w-0 flex-1 items-center justify-between gap-3 pb-4">
                                  <div className="min-w-0">
                                    <div className="flex items-center gap-2">
                                      <span className="text-sm font-medium text-gray-900">
                                        Version {version.version_number}
                                      </span>
                                      {version.is_current && (
                                        <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-700">
                                          Actuelle
                                        </span>
                                      )}
                                    </div>
                                    <p className="text-xs text-gray-400">
                                      {formatFileSize(version.size_bytes)} · {formatDate(version.created_at)}
                                      {downloadingVersionId === version.id && (
                                        <span className="text-gray-500"> · Téléchargement…</span>
                                      )}
                                    </p>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={() => handleDownloadVersion(doc.id, version)}
                                    disabled={downloadingVersionId === version.id}
                                    title="Télécharger cette version"
                                    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-gray-200 text-gray-500 transition hover:border-indigo-300 hover:text-indigo-600 disabled:opacity-50"
                                  >
                                    <DownloadIcon className="h-3.5 w-3.5" />
                                  </button>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              }}
            />
          </div>
        </div>
      ))}

      {previewDoc && accessToken && (
        <DocumentPreviewModal
          projectId={project.id}
          documentId={previewDoc.id}
          filename={previewDoc.original_filename ?? "document"}
          accessToken={accessToken}
          onClose={() => setPreviewDoc(null)}
        />
      )}

    </div>
  )
}
