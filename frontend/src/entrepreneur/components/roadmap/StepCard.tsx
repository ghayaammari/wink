import { Check, Lock, Minus } from "lucide-react"
import type { RoadmapItemRead } from "../../api/roadmapApi"

interface StepCardProps {
  item: RoadmapItemRead
  /** Première étape débloquée à faire : mise en avant ("Prochaine étape"). */
  isNext: boolean
  /** Noms des prérequis pas encore faits, pour une étape verrouillée. */
  unmetPrerequisites: string[]
  /** Mise en page resserrée (route verticale mobile). */
  compact?: boolean
  onSelect: (nodeId: string) => void
}

type StepKind = "termine" | "en_cours" | "next" | "a_faire" | "verrouille" | "non_necessaire"

const ROOT_CLASS: Record<StepKind, string> = {
  termine: "border-mist-100 bg-white",
  en_cours: "border-mist-100 bg-white",
  a_faire: "border-mist-100 bg-white",
  next: "border-[1.5px] border-(--accent-solid) bg-[#fff8f6]",
  verrouille: "border-mist-100 bg-[#fafbfe]",
  non_necessaire: "border-dashed border-mist-200 bg-mist-50",
}

function StepIcon({ kind }: { kind: StepKind }) {
  switch (kind) {
    case "termine":
      return (
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-ok-100 text-ok-500">
          <Check className="h-4 w-4" strokeWidth={2.6} aria-hidden="true" />
        </span>
      )
    case "en_cours":
      return (
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" strokeWidth={2.4} strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9" className="stroke-sky-200" />
          <path d="M12 3a9 9 0 0 1 9 9" className="stroke-sky-600" />
        </svg>
      )
    case "next":
      return (
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" strokeWidth={2.4} aria-hidden="true">
          <circle cx="12" cy="12" r="9" className="stroke-coral-600" />
          <circle cx="12" cy="12" r="3.2" className="fill-coral-500" />
        </svg>
      )
    case "a_faire":
      return (
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" strokeWidth={2.4} aria-hidden="true">
          <circle cx="12" cy="12" r="9" className="stroke-mist-200" />
        </svg>
      )
    case "non_necessaire":
      return (
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-mist-100 text-navy-900/50">
          <Minus className="h-4 w-4" strokeWidth={2.4} aria-hidden="true" />
        </span>
      )
    case "verrouille":
      return (
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-lock-100 text-lock-500">
          <Lock className="h-[15px] w-[15px]" strokeWidth={2.2} aria-hidden="true" />
        </span>
      )
  }
}

function Pill({ children, className = "bg-mist-100", small = false }: { children: string; className?: string; small?: boolean }) {
  return (
    <span
      className={`whitespace-nowrap rounded-full font-semibold text-navy-900 ${small ? "px-2 py-[3px] text-[11px]" : "px-2.5 py-1 text-xs"} ${className}`}
    >
      {children}
    </span>
  )
}

/**
 * Carte d'une étape dans la vue "Parcours" — icône de statut, titre,
 * description (ou "Se débloque après : …" quand l'étape est verrouillée) et
 * pastilles. Toute la carte ouvre le popup de détail (StepDetailPopup, géré
 * par PlanActionPage) : les actions (marquer fait, preuve) n'y sont pas
 * dupliquées. Remplace PathStepCard (ancienne vue "Parcours" absolue).
 */
export default function StepCard({ item, isNext, unmetPrerequisites, compact = false, onSelect }: StepCardProps) {
  const kind: StepKind = item.statut === "a_faire" && isNext ? "next" : item.statut
  const blocking = item.node_snapshot.bloquant
  const description =
    kind === "verrouille"
      ? unmetPrerequisites.length > 0
        ? `Se débloque après : ${unmetPrerequisites.join(", ")}`
        : ""
      : item.node_snapshot.description

  return (
    <button
      type="button"
      onClick={() => onSelect(item.node_id)}
      className={`flex w-full rounded-[14px] border text-left transition hover:shadow-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--accent-solid) ${ROOT_CLASS[kind]} ${
        compact ? "flex-wrap items-start gap-3 px-3.5 py-3" : "items-center gap-4 px-5 py-3.5"
      }`}
    >
      <span className="flex h-8 w-8 shrink-0 items-center justify-center">
        <StepIcon kind={kind} />
      </span>

      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-2">
          <span
            className={`text-[15px] leading-[21px] ${kind === "next" ? "font-bold" : "font-semibold"} ${
              kind === "verrouille" ? "text-navy-900/70" : "text-navy-900"
            } ${compact ? "text-sm" : ""}`}
          >
            {item.node_snapshot.nom}
          </span>
          {kind === "next" && blocking && <Pill small>Bloquant</Pill>}
        </span>
        {description && (
          <span
            className={`mt-0.5 line-clamp-2 block text-[13px] leading-[19px] ${
              kind === "verrouille" ? "text-navy-900/65" : "text-navy-900/70"
            }`}
          >
            {description}
          </span>
        )}
      </span>

      <span className={`flex flex-wrap items-center gap-2.5 ${compact ? "w-full justify-start pl-11" : "justify-end"}`}>
        {kind === "termine" && <Pill className="bg-ok-100">Terminé</Pill>}
        {kind === "en_cours" && <Pill className="bg-sky-100">En cours</Pill>}
        {kind === "a_faire" && <Pill>À faire</Pill>}
        {kind === "non_necessaire" && <Pill>Non applicable</Pill>}
        {kind === "next" && <Pill className="bg-(--accent-tint) font-bold!">Prochaine étape</Pill>}
        {(kind === "en_cours" || kind === "a_faire" || kind === "verrouille") && blocking && <Pill small>Bloquant</Pill>}
        {kind === "next" && (
          <span
            className={`inline-flex items-center justify-center rounded-full bg-(--accent-solid) text-sm font-semibold whitespace-nowrap text-(--accent-on) ${
              compact ? "h-11 w-full" : "h-10 px-[18px]"
            }`}
          >
            Voir l'étape
          </span>
        )}
      </span>
    </button>
  )
}
