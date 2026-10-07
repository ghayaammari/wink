import { type ChangeEvent, type FormEvent, useRef, useState } from "react"
import { Link } from "react-router-dom"
import type { NameAvailabilityCheckRead, StatutDenomination, StatutMarque } from "../../api/nameAvailabilityApi"
import type { RoadmapItemRead, RoadmapItemSettableStatut } from "../../api/roadmapApi"
import { GROUPE_LABELS } from "./groupeLabels"

interface StepDetailPopupProps {
  item: RoadmapItemRead
  allItems: RoadmapItemRead[]
  onClose: () => void
  onToggleDone: (nodeId: string, statut: RoadmapItemSettableStatut) => Promise<void>
  onUploadProof: (nodeId: string, file: File) => Promise<void>
  nameAvailabilityHistory: NameAvailabilityCheckRead[]
  onCheckNameAvailability: (nomTeste: string) => Promise<void>
}

// Id du nœud roadmap correspondant au service 1.1.2 (vérificateur croisé de
// disponibilité du nom) — voir wink_roadmap_creation_juridique_v2.json (nœud
// qui regroupe l'ancien choix de dénomination et la vérification de
// disponibilité). Un seul nœud concerné : pas besoin d'une prop dédiée, ce
// composant sait déjà lequel.
const NAME_AVAILABILITY_NODE_ID = "choix_nom_societe"

// Nœuds roadmap avec une page de rédaction interactive dédiée — GÉNÉRALISÉ
// (25/09/2026) : c'était un simple id en dur (service 1.1.13 pacte, seul
// nœud concerné) avec un commentaire annonçant explicitement cette table de
// correspondance pour le jour où un 2e nœud (statuts, service 1.1.4) en
// aurait une. C'est fait ici — un 3e nœud de rédaction n'aura qu'une ligne
// à ajouter, pas un nouveau bloc JSX.
const DOCUMENT_GENERATION_NODE_ROUTES: Record<string, { route: string; label: string }> = {
  pacte_fondateurs: { route: "/entrepreneur/mon-projet/pacte-fondateurs-v2", label: "Rédiger le pacte de fondateurs" },
  // Roadmap v2 : deux étapes, une seule page de rédaction — le projet de statuts
  // (remis à la banque pour le dépôt du capital), puis la version définitive
  // à signer une fois le certificat de dépôt obtenu.
  redaction_statuts: { route: "/entrepreneur/mon-projet/statuts", label: "Rédiger le projet de statuts" },
  signature_statuts: { route: "/entrepreneur/mon-projet/statuts", label: "Finaliser les statuts" },
  // Service 1.1.5 — rédaction de l'annonce + journaux habilités du département.
  annonce_legale: { route: "/entrepreneur/mon-projet/annonce-legale", label: "Rédiger l'annonce légale" },
  // Page « Dirigeants » (company_officers) : les statuts en tirent le Président, etc.
  designation_dirigeants: { route: "/entrepreneur/mon-projet/dirigeants", label: "Renseigner les dirigeants" },
}

// Étapes dont la donnée source vit dans "Équipe & capital" (`project_associates`,
// socle partagé Groupe 5 : services 1.1.13 pacte / 1.1.4 statuts / 1.1.6 DBE /
// option IR) — voir TeamCapitalPage. (réalisé par OPENCODE)
const TEAM_CAPITAL_DATA_NODES = new Set([
  "associes_apports_capital",
  "pacte_fondateurs",
  "redaction_statuts",
  "signature_statuts",
  "declaration_beneficiaires_effectifs",
  "option_ir",
])

const STATUT_DENOMINATION_LABEL: Record<string, string> = {
  disponible: "libre",
  pris: "pris",
}

const STATUT_DENOMINATION_CLASS: Record<string, string> = {
  disponible: "bg-green-50 text-green-700",
  pris: "bg-red-50 text-red-700",
}

const STATUT_MARQUE_LABEL: Record<string, string> = {
  disponible: "libre",
  risque: "risque",
  pris: "prise",
}

const STATUT_MARQUE_CLASS: Record<string, string> = {
  disponible: "bg-green-50 text-green-700",
  risque: "bg-amber-50 text-amber-700",
  pris: "bg-red-50 text-red-700",
}

// Verdict synthétique (Nom, Marque) -> { ton, libellé, sous-texte} — validé
// avec l'utilisateur via une maquette avant implémentation (voir échange du
// 2026-09-12). Règle métier fixe, indépendante du nom testé : recalculée ici
// à partir des 2 statuts déjà renvoyés par le backend, pas stockée en base.
// Priorité au Nom (bloquant pour l'immatriculation elle-même) ; la Marque ne
// nuance qu'un Nom déjà libre.
type VerdictTone = "green" | "amber" | "red"

interface Verdict {
  tone: VerdictTone
  label: string
  sub: string
}

function verdictCombinaison(statutDenomination: StatutDenomination, statutMarque: StatutMarque): Verdict {
  if (statutDenomination === "pris") {
    return { tone: "red", label: "Nom à changer", sub: "Dénomination déjà prise par une entreprise active" }
  }
  if (statutMarque === "disponible") {
    return { tone: "green", label: "Disponible", sub: "Aucun conflit détecté" }
  }
  return {
    tone: "amber",
    label: "Utilisable avec prudence",
    sub: statutMarque === "pris" ? "Marque déjà déposée" : "Conflit de marque partiel",
  }
}

const VERDICT_BG_CLASS: Record<VerdictTone, string> = {
  green: "bg-green-50",
  amber: "bg-amber-50",
  red: "bg-red-50",
}

const VERDICT_TEXT_CLASS: Record<VerdictTone, string> = {
  green: "text-green-700",
  amber: "text-amber-700",
  red: "text-red-700",
}

function VerdictIcon({ tone }: { tone: VerdictTone }) {
  const className = `h-4 w-4 shrink-0 ${VERDICT_TEXT_CLASS[tone]}`
  if (tone === "green") {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className={className}>
        <circle cx="12" cy="12" r="9" />
        <path strokeLinecap="round" strokeLinejoin="round" d="M8.5 12.5l2.5 2.5 5-5" />
      </svg>
    )
  }
  if (tone === "amber") {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className={className}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 3l9.5 16.5a1 1 0 0 1-.87 1.5H3.37a1 1 0 0 1-.87-1.5L12 3z" />
        <line x1="12" y1="9.5" x2="12" y2="14" strokeLinecap="round" />
        <circle cx="12" cy="17.2" r="0.15" fill="currentColor" stroke="none" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className={className}>
      <circle cx="12" cy="12" r="9" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 9l6 6M15 9l-6 6" />
    </svg>
  )
}

const STATUT_LABEL: Record<string, string> = {
  verrouille: "Verrouillé",
  a_faire: "À faire",
  en_cours: "En cours",
  termine: "Fait",
  non_necessaire: "Non nécessaire",
}

// Couleurs de statut : tokens de marque (index.css) — lisibles sur l'en-tête
// marine comme sur fond clair.
const STATUT_BADGE_CLASS: Record<string, string> = {
  verrouille: "bg-lock-100 text-navy-900/70",
  a_faire: "bg-[#ffe7e2] text-navy-900",
  en_cours: "bg-sky-100 text-sky-600",
  termine: "bg-ok-100 text-ok-500",
  non_necessaire: "bg-mist-100 text-navy-900/60",
}

// Découpe `details_pratiques` (un paragraphe) en puces, une par phrase. Dette
// technique assumée : heuristique côté front — une abréviation inattendue
// ("art.", "al."...) est protégée, pas toutes. Le jour où un champ liste est
// ajouté au JSON/seed, cette fonction disparaît.
const ABBREVIATIONS_BEFORE_PERIOD = /\b(art|al|etc|cf|éd|env|ex)\.$/i
function splitIntoPoints(text: string | null): string[] {
  if (!text) return []
  const sentences = text.split(/(?<=\.)\s+(?=[A-ZÀÂÉÈÊÎÔÛ«])/)
  const points: string[] = []
  for (const sentence of sentences) {
    const last = points[points.length - 1]
    if (last !== undefined && ABBREVIATIONS_BEFORE_PERIOD.test(last)) {
      points[points.length - 1] = `${last} ${sentence}`
    } else {
      points.push(sentence.trim())
    }
  }
  return points.filter(Boolean)
}

function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      className={`h-[18px] w-[18px] shrink-0 text-navy-900 transition-transform ${open ? "rotate-90" : ""}`}
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="m8.25 4.5 7.5 7.5-7.5 7.5" />
    </svg>
  )
}

/**
 * Détail d'une étape en popup — ouvert par un clic sur un nœud du graphe
 * (voir RoadmapGraphCanvas → StepNode). Reprend les actions qui étaient avant
 * inline dans StepNode.tsx (cocher fait, déposer une preuve), plus la liste
 * des prérequis, rendue possible par `depends_on` (exposé par le backend
 * depuis cette implémentation — voir roadmap_service._dependencies_map).
 *
 * "Marquer comme non nécessaire" n'est proposé que pour les étapes non
 * bloquantes (`node_snapshot.bloquant === false`) : une étape bloquante ne
 * peut légitimement pas être ignorée (voir seed_roadmap_nodes, colonne
 * `bloquant`).
 */
export default function StepDetailPopup({
  item,
  allItems,
  onClose,
  onToggleDone,
  onUploadProof,
  nameAvailabilityHistory,
  onCheckNameAvailability,
}: StepDetailPopupProps) {
  const [isUpdating, setIsUpdating] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [nomTeste, setNomTeste] = useState("")
  const [isChecking, setIsChecking] = useState(false)
  const [checkError, setCheckError] = useState<string | null>(null)

  // Sections secondaires repliées à l'ouverture (état propre à chaque ouverture
  // du popup : le composant est démonté à la fermeture).
  const [infoOpen, setInfoOpen] = useState(false)
  const [legalOpen, setLegalOpen] = useState(false)

  const node = item.node_snapshot
  const isDone = item.statut === "termine"
  const isSkipped = item.statut === "non_necessaire"
  const canMarkSkippable = !node.bloquant && !isSkipped
  const infoPoints = splitIntoPoints(node.details_pratiques)

  const prerequisites = item.depends_on
    .map((depId) => allItems.find((candidate) => candidate.node_id === depId))
    .filter((dep): dep is RoadmapItemRead => dep !== undefined)

  async function runAction(action: () => Promise<void>) {
    setError(null)
    setIsUpdating(true)
    try {
      await action()
    } catch {
      setError("Impossible de mettre à jour cette étape.")
    } finally {
      setIsUpdating(false)
    }
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) handleUpload(file)
    // Permet de réimporter le même fichier deux fois de suite (sinon
    // `onChange` ne se redéclenche pas si la sélection ne change pas) — même
    // pattern que MyProjectPage.handleFileChange / l'ancien StepNode.
    event.target.value = ""
  }

  async function handleUpload(file: File) {
    setError(null)
    setIsUploading(true)
    try {
      await onUploadProof(item.node_id, file)
    } catch {
      setError("Échec de l'envoi de la preuve.")
    } finally {
      setIsUploading(false)
    }
  }

  async function handleCheckName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!nomTeste.trim()) return
    setCheckError(null)
    setIsChecking(true)
    try {
      await onCheckNameAvailability(nomTeste.trim())
      setNomTeste("")
    } catch {
      setCheckError("Échec de la vérification — réessaie dans un instant.")
    } finally {
      setIsChecking(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/55 p-4" onClick={onClose}>
      <div
        className="flex max-h-[85vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        {/* En-tête fixe : statut, caractère bloquant, groupe, titre. */}
        <div className="flex shrink-0 flex-col gap-3 bg-navy-900 px-6 py-5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  STATUT_BADGE_CLASS[item.statut] ?? "bg-mist-100 text-navy-900/60"
                }`}
              >
                {STATUT_LABEL[item.statut] ?? item.statut}
              </span>
              {node.bloquant && (
                <span className="inline-flex rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-semibold text-white">
                  Bloquant
                </span>
              )}
              <span className="text-xs text-white/65">{GROUPE_LABELS[item.groupe] ?? item.groupe}</span>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Fermer"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/10 text-white transition hover:bg-white/20"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.6}
                className="h-[18px] w-[18px]"
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18 18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
          <h2 className="text-xl font-normal leading-tight tracking-tight text-white">{node.nom}</h2>
        </div>

        {/* Corps : seul cet espace défile, l'en-tête et le pied restent en place. */}
        <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-6 py-5">
          <div className="flex flex-col gap-1.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-coral-600">Ce que tu dois faire</span>
            <p className="text-sm leading-relaxed text-navy-900/80">{node.description}</p>
          </div>

          {DOCUMENT_GENERATION_NODE_ROUTES[item.node_id] && (
            <Link
              to={DOCUMENT_GENERATION_NODE_ROUTES[item.node_id].route}
              onClick={onClose}
              className="flex min-h-12 items-center justify-between gap-3 rounded-full border-[1.5px] border-navy-900 px-5 py-3 text-sm font-semibold text-navy-900 transition hover:bg-navy-900 hover:text-white"
            >
              <span>{DOCUMENT_GENERATION_NODE_ROUTES[item.node_id].label}</span>
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.8}
                className="h-[18px] w-[18px]"
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 4.5 21 12m0 0-7.5 7.5M21 12H3" />
              </svg>
            </Link>
          )}

          {TEAM_CAPITAL_DATA_NODES.has(item.node_id) && (
            <div className="rounded-2xl border border-sky-200 bg-sky-100 p-4 text-xs leading-relaxed text-navy-900">
              Données utilisées : cette étape s'appuie sur ta répartition du capital et des droits de vote.{" "}
              <Link
                to="/entrepreneur/mon-projet/equipe-capital"
                className="font-semibold text-sky-600 underline hover:text-navy-900"
              >
                Gérer les associés dans « Équipe & capital »
              </Link>
            </div>
          )}

          {item.node_id === NAME_AVAILABILITY_NODE_ID && (
            <div className="flex flex-col gap-2 rounded-2xl border border-mist-200 bg-mist-50 p-4">
              <span className="text-xs font-semibold text-navy-900">Vérifier la disponibilité d'un nom</span>
              <form onSubmit={handleCheckName} className="flex items-center gap-2">
                <input
                  type="text"
                  value={nomTeste}
                  onChange={(event) => setNomTeste(event.target.value)}
                  placeholder="Nom à tester"
                  className="flex-1 rounded-full border border-mist-200 bg-white px-4 py-2 text-xs text-navy-900 focus:border-coral-500 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={isChecking || !nomTeste.trim()}
                  className="shrink-0 rounded-full bg-navy-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-navy-800 disabled:opacity-50"
                >
                  {isChecking ? "Vérification..." : "Vérifier"}
                </button>
              </form>

              {checkError && <p className="text-xs text-red-600">{checkError}</p>}

              {nameAvailabilityHistory.length > 0 && (
                <div className="flex flex-col gap-1">
                  {nameAvailabilityHistory.map((check) => {
                    const verdict = verdictCombinaison(check.statut_denomination, check.statut_marque)
                    return (
                      <div key={check.id} className="flex flex-col gap-1.5 rounded-xl bg-white px-3 py-2.5">
                        <span className="text-xs font-medium text-navy-900">{check.nom_teste}</span>

                        {/* Verdict en avant — le détail (badges ci-dessous) reste
                            visible mais secondaire. Voir échange du 2026-09-12 :
                            deux badges bruts obligeaient l'entrepreneur à faire
                            lui-même la synthèse juridique Nom vs Marque. */}
                        <div className={`flex items-center gap-2 rounded-lg px-2 py-1.5 ${VERDICT_BG_CLASS[verdict.tone]}`}>
                          <VerdictIcon tone={verdict.tone} />
                          <div className="flex flex-col gap-0.5">
                            <span className={`text-[12px] font-semibold ${VERDICT_TEXT_CLASS[verdict.tone]}`}>
                              {verdict.label}
                            </span>
                            <span className="text-[10px] text-gray-500">{verdict.sub}</span>
                          </div>
                        </div>

                        <div className="flex shrink-0 gap-1">
                          <span
                            className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                              STATUT_DENOMINATION_CLASS[check.statut_denomination] ?? "bg-gray-100 text-gray-500"
                            }`}
                          >
                            Nom : {STATUT_DENOMINATION_LABEL[check.statut_denomination] ?? check.statut_denomination}
                          </span>
                          <span
                            className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                              STATUT_MARQUE_CLASS[check.statut_marque] ?? "bg-gray-100 text-gray-500"
                            }`}
                          >
                            Marque : {STATUT_MARQUE_LABEL[check.statut_marque] ?? check.statut_marque}
                          </span>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          {(prerequisites.length > 0 || item.statut === "verrouille") && (
            <div className="flex flex-col gap-2.5 rounded-2xl border border-sky-200 bg-sky-100 p-4">
              {item.statut === "verrouille" && (
                <p className="text-[13px] leading-snug text-navy-900">
                  Verrouillée tant que les étapes requises ne sont pas terminées. Tu peux quand même la cocher si tu
                  l'as déjà faite.
                </p>
              )}
              {prerequisites.length > 0 && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-sky-600">Étapes requises</span>
                  {prerequisites.map((dep) => (
                    <div
                      key={dep.node_id}
                      className="flex items-center justify-between gap-2 rounded-xl bg-white px-3 py-2"
                    >
                      <span className="text-[13px] text-navy-900">{dep.node_snapshot.nom}</span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          STATUT_BADGE_CLASS[dep.statut] ?? "bg-mist-100 text-navy-900/60"
                        }`}
                      >
                        {STATUT_LABEL[dep.statut] ?? dep.statut}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {item.preuve_requise && (
            <div className="flex flex-col gap-3 rounded-2xl border border-mist-200 p-4">
              <div className="flex items-center gap-2.5">
                <span className="flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-full bg-[#ffe7e2] text-coral-600">
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.7}
                    className="h-4 w-4"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="m18.375 12.739-7.693 7.693a4.5 4.5 0 0 1-6.364-6.364l10.94-10.94A3 3 0 1 1 19.5 7.372L8.552 18.32m.009-.01-.01.01m5.699-9.941-7.81 7.81a1.5 1.5 0 0 0 2.112 2.13"
                    />
                  </svg>
                </span>
                <div className="flex flex-col">
                  <span className="text-sm font-semibold text-navy-900">Preuve à déposer</span>
                  {item.preuve_attendue && <span className="text-[12.5px] text-navy-900/70">{item.preuve_attendue}</span>}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="application/pdf,image/png,image/jpeg"
                  onChange={handleFileChange}
                  className="hidden"
                  id={`proof-upload-${item.node_id}`}
                />
                <label
                  htmlFor={`proof-upload-${item.node_id}`}
                  className={`flex min-h-11 cursor-pointer items-center rounded-full border-[1.5px] border-dashed border-coral-600 bg-[#fff7f5] px-4 text-[13px] font-semibold text-coral-600 transition hover:bg-[#ffe7e2] ${
                    isUploading ? "pointer-events-none opacity-50" : ""
                  }`}
                >
                  {isUploading ? "Envoi en cours..." : item.proof_document_url ? "Remplacer la preuve" : "Ajouter une preuve"}
                </label>
                {item.proof_document_url ? (
                  <a
                    href={item.proof_document_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs font-medium text-sky-600 underline hover:text-navy-900"
                  >
                    Voir le document
                  </a>
                ) : (
                  <span className="text-xs text-navy-900/55">PDF, PNG ou JPG</span>
                )}
              </div>
            </div>
          )}

          {/* Infos secondaires repliées par défaut : elles n'encombrent pas
              l'ouverture du popup mais restent à un clic. */}
          {infoPoints.length > 0 && (
            <div className="flex flex-col gap-2">
              <button
                type="button"
                onClick={() => setInfoOpen((open) => !open)}
                aria-expanded={infoOpen}
                className="flex min-h-12 w-full items-center gap-3 rounded-2xl border border-mist-200 bg-mist-50 px-4 py-3 text-left text-navy-900 transition hover:border-sky-500"
              >
                <span className="flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-full bg-sky-100 text-sky-600">
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.7}
                    className="h-4 w-4"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M12 18v-5.25m0 0a6.01 6.01 0 0 0 1.5-.189m-1.5.189a6.01 6.01 0 0 1-1.5-.189m3.75 7.478a12.06 12.06 0 0 1-4.5 0m3.75 2.383a14.406 14.406 0 0 1-3 0M14.25 18v-.192c0-.983.658-1.823 1.508-2.316a7.5 7.5 0 1 0-7.517 0c.85.493 1.509 1.333 1.509 2.316V18"
                    />
                  </svg>
                </span>
                <span className="flex flex-1 flex-col">
                  <span className="text-sm font-semibold">À savoir</span>
                  <span className="text-xs text-navy-900/60">
                    {infoPoints.length} {infoPoints.length > 1 ? "points pratiques" : "point pratique"}
                  </span>
                </span>
                <Chevron open={infoOpen} />
              </button>
              {infoOpen && (
                <ul className="flex list-disc flex-col gap-2 py-1 pl-9 pr-2 text-[13.5px] leading-relaxed text-navy-900/80">
                  {infoPoints.map((point) => (
                    <li key={point}>{point}</li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {node.source_legale && (
            <div className="flex flex-col gap-2">
              <button
                type="button"
                onClick={() => setLegalOpen((open) => !open)}
                aria-expanded={legalOpen}
                className="flex min-h-12 w-full items-center gap-3 rounded-2xl border border-mist-200 bg-white px-4 py-3 text-left text-navy-900 transition hover:border-sky-500"
              >
                <span className="flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-full bg-mist-100 text-navy-800">
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.7}
                    className="h-4 w-4"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M12 6.04v12.5m0-12.5a8.97 8.97 0 0 0-6-2.29c-1.05 0-2.06.18-3 .51v12.5c.94-.33 1.95-.51 3-.51 2.3 0 4.4.86 6 2.29m0-12.5a8.97 8.97 0 0 1 6-2.29c1.05 0 2.06.18 3 .51v12.5c-.94-.33-1.95-.51-3-.51-2.3 0-4.4.86-6 2.29"
                    />
                  </svg>
                </span>
                <span className="flex-1 text-sm font-semibold">Base légale</span>
                <Chevron open={legalOpen} />
              </button>
              {legalOpen && (
                <p className="py-0.5 pl-9 pr-2 text-[13px] leading-relaxed text-navy-900/75">{node.source_legale}</p>
              )}
            </div>
          )}
        </div>

        {/* Pied fixe : l'action principale est toujours au même endroit, quelle
            que soit l'étape. */}
        <div className="flex shrink-0 flex-col gap-2 border-t border-mist-100 bg-white px-6 py-4">
          {error && <p className="text-xs text-red-600">{error}</p>}
          {canMarkSkippable && (
            <button
              type="button"
              disabled={isUpdating}
              onClick={() => runAction(() => onToggleDone(item.node_id, "non_necessaire"))}
              className="self-center text-xs font-medium text-navy-900/60 underline transition hover:text-navy-900 disabled:opacity-50"
            >
              Marquer comme non nécessaire
            </button>
          )}
          <button
            type="button"
            disabled={isUpdating}
            onClick={() => runAction(() => onToggleDone(item.node_id, isDone ? "a_faire" : "termine"))}
            className={`flex min-h-12 items-center justify-center gap-2 rounded-full px-5 py-3.5 text-[15px] font-semibold transition disabled:opacity-50 ${
              isDone
                ? "border-[1.5px] border-navy-900 bg-white text-navy-900 hover:bg-mist-50"
                : "bg-coral-500 text-navy-900 hover:bg-coral-600 hover:text-white"
            }`}
          >
            {!isDone && (
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={2.2}
                className="h-[18px] w-[18px]"
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="m4.5 12.75 6 6 9-13.5" />
              </svg>
            )}
            {isDone ? "Marquer à faire" : "Marquer comme terminée"}
          </button>
        </div>
      </div>
    </div>
  )
}
