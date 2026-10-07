import { useId, useMemo } from "react"
import { Car, Check, Lock } from "lucide-react"
import { computeRoadGeometry, ROAD_VIEWBOX } from "./roadmapRoadGeometry"
import type { RoadmapPhase } from "./roadmapPhases"

interface PhaseRoadProps {
  phases: RoadmapPhase[]
  currentIndex: number
  selectedIndex: number
  onSelect: (index: number) => void
}

const MARKER_BASE =
  "absolute aspect-square -translate-x-1/2 -translate-y-1/2 cursor-pointer rounded-full border-[3px] p-0 flex items-center justify-center transition-[box-shadow,scale] duration-200"
const MARKER_STATUS = {
  done: "border-white bg-ok-500 text-white",
  current: "border-white bg-(--accent-solid) text-(--accent-on)",
  upcoming: "border-mist-200 bg-white text-lock-500",
} as const

/** Écart (en unités du viewBox) entre le centre d'un virage et son titre. */
const LABEL_GAP = 40

/**
 * Route noire sinueuse (grand écran) : un virage par phase, marqueur de
 * statut sur la route, titre posé à l'extérieur du virage. Le tracé est un SVG
 * étiré à la largeur du conteneur ; marqueurs et titres sont des éléments HTML
 * positionnés en % pour rester nets, et leur taille suit la largeur de la
 * route (unités `cqi` d'un conteneur de requête) plutôt que celle de l'écran.
 */
export default function PhaseRoad({ phases, currentIndex, selectedIndex, onSelect }: PhaseRoadProps) {
  const clipId = useId()
  const geometry = useMemo(() => computeRoadGeometry(phases.length), [phases.length])
  const { width, height } = ROAD_VIEWBOX

  // Tronçon parcouru : jusqu'au virage de la phase courante (pointillés verts).
  const nothingDoneYet = currentIndex === 0 && phases[0].doneCount === 0
  const progressEndX =
    currentIndex === -1 ? geometry.endX : nothingDoneYet ? geometry.startX : geometry.stops[currentIndex].x

  // Deux titres du même côté sont distants de 2 virages : c'est ce qui borne leur largeur.
  const labelWidthCqi = Math.min(21, ((2 * geometry.step) / width) * 100 * 0.95)

  return (
    <div className="overflow-hidden rounded-[20px] border border-mist-100 bg-white px-[clamp(8px,2vw,28px)] pt-3 pb-2">
      <div style={{ containerType: "inline-size" }}>
        <div className="relative w-full" style={{ aspectRatio: `${width} / ${height}` }}>
          <svg
            viewBox={`0 0 ${width} ${height}`}
            preserveAspectRatio="none"
            className="absolute inset-0 h-full w-full overflow-visible"
            aria-hidden="true"
            focusable="false"
          >
            <defs>
              <clipPath id={clipId}>
                <rect x={geometry.startX} y={0} width={Math.max(0, progressEndX - geometry.startX)} height={height} />
              </clipPath>
            </defs>
            {/* Bord clair, asphalte, pointillés blancs, puis pointillés verts sur le tronçon parcouru. */}
            <path d={geometry.d} fill="none" strokeWidth={54} strokeLinejoin="round" className="stroke-mist-200" />
            <path d={geometry.d} fill="none" strokeWidth={48} strokeLinejoin="round" className="stroke-road" />
            <path d={geometry.d} fill="none" strokeWidth={3} strokeDasharray="14 14" className="stroke-white" />
            <path
              d={geometry.d}
              fill="none"
              strokeWidth={3.4}
              strokeDasharray="14 14"
              clipPath={`url(#${clipId})`}
              className="stroke-ok-300"
            />
          </svg>

          {phases.map((phase, index) => {
            const stop = geometry.stops[index]
            const left = `${(stop.x / width) * 100}%`
            const isSelected = index === selectedIndex
            const labelY = stop.labelAbove ? stop.y - LABEL_GAP : stop.y + LABEL_GAP
            const Icon = phase.status === "done" ? Check : phase.status === "current" ? Car : Lock

            return (
              <div key={phase.groupe}>
                {/* Le titre est le contrôle accessible ; le marqueur n'est qu'une cible de clic en plus. */}
                <button
                  type="button"
                  aria-hidden="true"
                  tabIndex={-1}
                  onClick={() => onSelect(index)}
                  className={`${MARKER_BASE} ${MARKER_STATUS[phase.status]} ${
                    isSelected ? "scale-105 shadow-[0_0_0_5px_var(--accent-tint),0_0_0_7px_var(--accent-solid)]" : ""
                  }`}
                  style={{ left, top: `${(stop.y / height) * 100}%`, width: "clamp(28px, 4.4cqi, 46px)" }}
                >
                  <Icon className="h-[46%] w-[46%]" strokeWidth={phase.status === "done" ? 2.6 : 2.2} aria-hidden="true" />
                </button>

                <button
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => onSelect(index)}
                  className={`absolute -translate-x-1/2 rounded-xl px-2 py-1.5 text-center leading-[1.3] text-navy-900 transition-colors hover:bg-mist-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--accent-solid) ${
                    stop.labelAbove ? "-translate-y-full" : ""
                  } ${isSelected ? "bg-(--accent-tint) hover:bg-(--accent-tint)" : ""}`}
                  style={{
                    left,
                    top: `${(labelY / height) * 100}%`,
                    width: `${labelWidthCqi}cqi`,
                    fontSize: "clamp(11px, 1.45cqi, 15px)",
                  }}
                >
                  <span className={`block ${isSelected ? "font-bold" : "font-semibold"}`}>{phase.label}</span>
                  <span className="mt-0.5 block text-[0.86em] text-navy-900/70 tabular-nums">
                    {phase.doneCount} / {phase.items.length}
                  </span>
                  {index === currentIndex && (
                    <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-(--accent-solid) px-2 py-0.5 text-[0.8em] font-bold text-(--accent-on)">
                      <Car className="h-[1.2em] w-[1.2em]" aria-hidden="true" />
                      Vous êtes ici
                    </span>
                  )}
                </button>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
