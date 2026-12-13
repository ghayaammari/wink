import type { RoadmapViewMode } from "./roadmapLayout"

interface RoadmapViewToggleProps {
  value: RoadmapViewMode
  onChange: (mode: RoadmapViewMode) => void
}

const OPTIONS: { mode: RoadmapViewMode; label: string }[] = [
  { mode: "parcours", label: "Parcours" },
  { mode: "graphe", label: "Graphe" },
]

/** Bascule entre la vue "Parcours" (route par phases, par défaut) et la vue
 * "Graphe" (dépendances entre étapes, voir GroupeNodes). */
export default function RoadmapViewToggle({ value, onChange }: RoadmapViewToggleProps) {
  return (
    <div role="group" aria-label="Affichage" className="inline-flex gap-1 rounded-[10px] border border-mist-100 bg-white p-1">
      {OPTIONS.map(({ mode, label }) => {
        const isActive = value === mode
        return (
          <button
            key={mode}
            type="button"
            aria-pressed={isActive}
            onClick={() => onChange(mode)}
            className={`h-8 rounded-[7px] px-4 text-[13px] transition ${
              isActive
                ? "bg-(--accent-tint) font-semibold text-navy-900"
                : "font-medium text-navy-900/70 hover:text-navy-900"
            }`}
          >
            {label}
          </button>
        )
      })}
    </div>
  )
}
