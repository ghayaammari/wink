import { motion } from "motion/react"
import type { RoadmapItemRead } from "../../api/roadmapApi"
import { unmetPrerequisiteNames, type RoadmapPhase } from "./roadmapPhases"
import StepCard from "./StepCard"

interface PhaseStepListProps {
  phase: RoadmapPhase
  /** Tous les items (prérequis éventuellement dans une autre phase). */
  byId: Map<string, RoadmapItemRead>
  nextNodeId: string | null
  compact?: boolean
  onSelectNode: (nodeId: string) => void
}

/** Liste des étapes d'une phase ; les cartes apparaissent l'une après l'autre. */
export default function PhaseStepList({ phase, byId, nextNodeId, compact = false, onSelectNode }: PhaseStepListProps) {
  return (
    <div className="flex flex-col gap-2.5">
      {phase.items.map((item, index) => (
        <motion.div
          key={item.node_id}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: index * 0.045, ease: [0.2, 0.8, 0.2, 1] }}
        >
          <StepCard
            item={item}
            isNext={item.node_id === nextNodeId}
            unmetPrerequisites={unmetPrerequisiteNames(item, byId)}
            compact={compact}
            onSelect={onSelectNode}
          />
        </motion.div>
      ))}
    </div>
  )
}
