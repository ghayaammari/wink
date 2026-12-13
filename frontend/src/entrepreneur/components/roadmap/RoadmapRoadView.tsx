import { useMemo, useState } from "react"
import { AnimatePresence, motion } from "motion/react"
import type { RoadmapItemRead } from "../../api/roadmapApi"
import PhaseAccordion from "./PhaseAccordion"
import PhasePanel from "./PhasePanel"
import PhaseRoad from "./PhaseRoad"
import { buildRoadmapProgress } from "./roadmapPhases"

interface RoadmapRoadViewProps {
  items: RoadmapItemRead[]
  onSelectNode: (nodeId: string) => void
}

/**
 * Vue "Parcours" du Plan d'action. Grand écran (≥ 900 px) : route noire
 * sinueuse, un virage par phase ; cliquer une phase affiche ses étapes
 * dessous (PhasePanel). Écran étroit : route verticale en accordéon
 * (PhaseAccordion). Les deux dispositions sont dans le DOM et l'une est
 * masquée en CSS (pas de test de largeur en JS : pas de saut au
 * redimensionnement). Le détail d'une étape s'ouvre dans le popup commun
 * (StepDetailPopup, géré par PlanActionPage).
 */
export default function RoadmapRoadView({ items, onSelectNode }: RoadmapRoadViewProps) {
  const progress = useMemo(() => buildRoadmapProgress(items), [items])
  const byId = useMemo(() => new Map(items.map((item) => [item.node_id, item])), [items])
  const [selected, setSelected] = useState(() => Math.max(progress.currentIndex, 0))

  const { phases, currentIndex, nextItem } = progress
  if (phases.length === 0) return null

  // La liste de phases peut changer après un rechargement : on reste dans les bornes.
  const selectedIndex = Math.min(selected, phases.length - 1)
  const nextNodeId = nextItem?.node_id ?? null

  return (
    <>
      <div className="hidden flex-col gap-5 min-[900px]:flex">
        <PhaseRoad phases={phases} currentIndex={currentIndex} selectedIndex={selectedIndex} onSelect={setSelected} />
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={selectedIndex}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 6 }}
            transition={{ duration: 0.15 }}
          >
            <PhasePanel
              phase={phases[selectedIndex]}
              index={selectedIndex}
              byId={byId}
              nextNodeId={nextNodeId}
              onSelectNode={onSelectNode}
            />
          </motion.div>
        </AnimatePresence>
      </div>

      <div className="min-[900px]:hidden">
        <PhaseAccordion
          phases={phases}
          currentIndex={currentIndex}
          byId={byId}
          nextNodeId={nextNodeId}
          onSelectNode={onSelectNode}
        />
      </div>
    </>
  )
}
