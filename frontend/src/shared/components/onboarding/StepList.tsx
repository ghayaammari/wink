import { Check, type LucideIcon } from "lucide-react"

/** Une étape du parcours, telle que l'affiche le panneau de gauche. Type
 * générique : les onboardings entrepreneur, chercheur et investisseur
 * fournissent chacun leur liste, ce composant ne connaît aucun métier. */
export interface StepItem {
  id: string
  label: string
  description: string
  icon: LucideIcon
  /** Une étape terminée n'est cliquable que si y revenir est sans effet de
   * bord (ex : l'écran qui crée le projet ne doit pas être rejoué). */
  canRevisit?: boolean
}

interface StepListProps {
  steps: StepItem[]
  currentIndex: number
  onSelect: (index: number) => void
}

/** Liste verticale des étapes : un cercle avec icône par étape, relié par un
 * trait. Seule l'étape en cours affiche sa description. */
export default function StepList({ steps, currentIndex, onSelect }: StepListProps) {
  return (
    <ol className="flex flex-col">
      {steps.map((step, index) => {
        const isDone = index < currentIndex
        const isCurrent = index === currentIndex
        const isClickable = isDone && step.canRevisit !== false
        const Icon = step.icon

        const circleClass = isDone
          ? "bg-coral-600 text-white"
          : isCurrent
            ? "border-2 border-coral-600 bg-white text-coral-600"
            : "border border-navy-900/20 bg-white text-navy-900/45"

        const circle = (
          <span
            className={`relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition ${circleClass}`}
          >
            <Icon size={16} strokeWidth={2} aria-hidden="true" />
            {isDone && (
              <span className="absolute -right-1 -bottom-1 flex h-4 w-4 items-center justify-center rounded-full border border-coral-600 bg-white text-coral-600">
                <Check size={9} strokeWidth={4} aria-hidden="true" />
              </span>
            )}
          </span>
        )

        const text = (
          <span className="flex flex-col gap-1 pt-1.5 pb-7 text-left">
            <span
              className={`text-[15px] leading-5 ${
                isCurrent ? "font-semibold text-navy-900" : isDone ? "font-medium text-navy-900" : "font-medium text-navy-900/65"
              }`}
            >
              {step.label}
            </span>
            {isCurrent && <span className="max-w-[280px] text-[13px] leading-[19px] text-navy-900/70">{step.description}</span>}
          </span>
        )

        return (
          <li key={step.id} className="flex gap-4" aria-current={isCurrent ? "step" : undefined}>
            <div className="flex flex-col items-center">
              {circle}
              {index < steps.length - 1 && (
                <span className={`my-0.5 w-0.5 flex-1 rounded-full ${isDone ? "bg-coral-600" : "bg-navy-900/15"}`} />
              )}
            </div>
            {isClickable ? (
              <button
                type="button"
                onClick={() => onSelect(index)}
                className="rounded-md text-left hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-coral-600"
              >
                {text}
              </button>
            ) : (
              text
            )}
          </li>
        )
      })}
    </ol>
  )
}
