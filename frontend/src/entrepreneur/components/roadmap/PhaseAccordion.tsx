import { useState } from "react"
import { AnimatePresence, motion } from "motion/react"
import { Car, Check, ChevronDown, Lock } from "lucide-react"
import type { RoadmapItemRead } from "../../api/roadmapApi"
import PhaseStepList from "./PhaseStepList"
import type { RoadmapPhase } from "./roadmapPhases"

interface PhaseAccordionProps {
  phases: RoadmapPhase[]
  currentIndex: number
  byId: Map<string, RoadmapItemRead>
  nextNodeId: string | null
  onSelectNode: (nodeId: string) => void
}

/** Pointillés centraux de la route verticale : verts sur une phase terminée. */
function dashStyle(done: boolean) {
  const color = done ? "var(--color-ok-300)" : "#fff"
  return { backgroundImage: `repeating-linear-gradient(180deg, ${color} 0 10px, transparent 10px 20px)` }
}

/**
 * Route verticale (mobile / écran étroit) : une ligne par phase, sur une route
 * noire à gauche ; une seule phase ouverte à la fois, un second clic la
 * referme. Même contenu que la route horizontale (PhaseStepList), autre
 * disposition : une route sinueuse devient illisible sous ~900 px.
 */
export default function PhaseAccordion({ phases, currentIndex, byId, nextNodeId, onSelectNode }: PhaseAccordionProps) {
  const [openIndex, setOpenIndex] = useState<number | null>(currentIndex >= 0 ? currentIndex : 0)

  return (
    <div className="flex flex-col gap-3">
      {phases.map((phase, index) => {
        const isOpen = openIndex === index
        const isFirst = index === 0
        const isLast = index === phases.length - 1
        const Icon = phase.status === "done" ? Check : phase.status === "current" ? Car : Lock
        const panelId = `phase-panel-${phase.groupe}`
        const hint =
          index === currentIndex ? " · Vous êtes ici" : phase.status === "done" ? " · Terminée" : " · À venir"

        return (
          <div key={phase.groupe} className="flex">
            <div className="relative w-12 shrink-0">
              <div
                className={`absolute left-2.5 w-7 bg-road ${isFirst ? "rounded-t-[14px]" : ""} ${
                  isLast ? "top-0 h-11 rounded-b-[14px]" : "top-0 -bottom-3"
                }`}
              >
                <div
                  className={`absolute left-3 w-1 ${isFirst ? "top-3" : "top-0"} ${isLast ? "bottom-2" : "bottom-0"}`}
                  style={dashStyle(phase.status === "done")}
                />
              </div>
              <span
                className={`absolute flex items-center justify-center rounded-full border-2 ${
                  phase.status === "current"
                    ? "top-[9px] left-1.5 h-9 w-9 border-white bg-(--accent-solid) text-(--accent-on)"
                    : phase.status === "done"
                      ? "top-3 left-[9px] h-[30px] w-[30px] border-white bg-ok-500 text-white"
                      : "top-3 left-[9px] h-[30px] w-[30px] border-mist-200 bg-white text-lock-500"
                }`}
              >
                <Icon className={phase.status === "current" ? "h-[18px] w-[18px]" : "h-3.5 w-3.5"} strokeWidth={2.4} aria-hidden="true" />
              </span>
            </div>

            <div className="flex min-w-0 flex-1 flex-col">
              <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={panelId}
                onClick={() => setOpenIndex(isOpen ? null : index)}
                className={`flex w-full items-center gap-2.5 rounded-xl border bg-white px-3.5 py-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--accent-solid) ${
                  index === currentIndex ? "border-(--accent-solid)" : "border-mist-100"
                }`}
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-sm leading-[19px] font-semibold text-navy-900">{phase.label}</span>
                  <span className="mt-0.5 block text-xs text-navy-900/70 tabular-nums">
                    {phase.doneCount} / {phase.items.length}
                    {hint}
                  </span>
                </span>
                <ChevronDown
                  className={`h-[18px] w-[18px] shrink-0 text-navy-900/60 transition-transform duration-300 ${isOpen ? "rotate-180" : ""}`}
                  aria-hidden="true"
                />
              </button>

              <AnimatePresence initial={false}>
                {isOpen && (
                  <motion.div
                    id={panelId}
                    key="panel"
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.3, ease: [0.2, 0.8, 0.2, 1] }}
                    className="overflow-hidden"
                  >
                    <div className="pt-2.5">
                      <PhaseStepList phase={phase} byId={byId} nextNodeId={nextNodeId} compact onSelectNode={onSelectNode} />
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        )
      })}
    </div>
  )
}
