import { motion } from "motion/react"
import type { RoadmapItemRead } from "../../api/roadmapApi"
import PhaseStepList from "./PhaseStepList"
import type { RoadmapPhase } from "./roadmapPhases"

interface PhasePanelProps {
  phase: RoadmapPhase
  /** Position de la phase dans la roadmap (0 = première). */
  index: number
  byId: Map<string, RoadmapItemRead>
  nextNodeId: string | null
  onSelectNode: (nodeId: string) => void
}

/** Panneau sous la route (grand écran) : en-tête de phase + ses étapes. */
export default function PhasePanel({ phase, index, byId, nextNodeId, onSelectNode }: PhasePanelProps) {
  const total = phase.items.length
  const percent = total > 0 ? Math.round((phase.doneCount / total) * 100) : 0
  const tail = phase.status === "done" ? "Terminée" : phase.status === "upcoming" ? "À venir" : `${phase.doneCount} sur ${total}`

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 className="text-lg leading-[26px] font-bold text-balance text-navy-900">
          Phase {index + 1} · {phase.label}
        </h2>
        <div className="h-2 min-w-24 flex-1 overflow-hidden rounded bg-mist-100">
          <motion.div
            className="h-full rounded bg-ok-500"
            initial={{ width: 0 }}
            animate={{ width: `${percent}%` }}
            transition={{ duration: 0.6, delay: 0.1, ease: [0.2, 0.8, 0.2, 1] }}
          />
        </div>
        <span className="text-[13px] font-semibold text-navy-900/70 tabular-nums">{tail}</span>
      </div>
      <PhaseStepList phase={phase} byId={byId} nextNodeId={nextNodeId} onSelectNode={onSelectNode} />
    </div>
  )
}
