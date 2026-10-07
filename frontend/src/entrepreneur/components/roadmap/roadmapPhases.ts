/**
 * Dérivation pure des phases de la roadmap (groupes) à partir des items de
 * l'API : progression, phase courante, prochaine étape, prérequis non
 * satisfaits. Aucune dépendance React/DOM — consommée par les vues
 * "Parcours" (RoadmapRoadView et ses enfants) et par l'en-tête de
 * PlanActionPage, pour qu'une seule définition de "phase courante" existe.
 */
import type { RoadmapItemRead } from "../../api/roadmapApi"
import { GROUPE_LABELS } from "./groupeLabels"

export type PhaseStatus = "done" | "current" | "upcoming"

export interface RoadmapPhase {
  groupe: string
  label: string
  items: RoadmapItemRead[]
  doneCount: number
  status: PhaseStatus
}

export interface RoadmapProgress {
  phases: RoadmapPhase[]
  /** Index de la première phase non terminée ; -1 si tout est terminé (ou vide). */
  currentIndex: number
  doneCount: number
  total: number
  /** Première étape débloquée à faire (statut "a_faire"), toutes phases confondues. */
  nextItem: RoadmapItemRead | null
}

/** "Non applicable" compte comme fait : l'étape ne bloque plus personne. */
export function isStepDone(item: RoadmapItemRead): boolean {
  return item.statut === "termine" || item.statut === "non_necessaire"
}

export function buildRoadmapProgress(items: RoadmapItemRead[]): RoadmapProgress {
  const groupes = Array.from(new Set(items.map((item) => item.groupe)))
  const drafts = groupes.map((groupe) => {
    const groupItems = items.filter((item) => item.groupe === groupe).sort((a, b) => a.ordre - b.ordre)
    return {
      groupe,
      label: GROUPE_LABELS[groupe] ?? groupe,
      items: groupItems,
      doneCount: groupItems.filter(isStepDone).length,
    }
  })

  const currentIndex = drafts.findIndex((phase) => phase.doneCount < phase.items.length)
  const phases: RoadmapPhase[] = drafts.map((phase, index) => ({
    ...phase,
    status: currentIndex === -1 || index < currentIndex ? "done" : index === currentIndex ? "current" : "upcoming",
  }))

  return {
    phases,
    currentIndex,
    doneCount: items.filter(isStepDone).length,
    total: items.length,
    nextItem: phases.flatMap((phase) => phase.items).find((item) => item.statut === "a_faire") ?? null,
  }
}

/** Noms des prérequis directs pas encore faits (y compris d'une autre phase). */
export function unmetPrerequisiteNames(item: RoadmapItemRead, byId: Map<string, RoadmapItemRead>): string[] {
  return item.depends_on
    .map((nodeId) => byId.get(nodeId))
    .filter((dep): dep is RoadmapItemRead => dep !== undefined && !isStepDone(dep))
    .map((dep) => dep.node_snapshot.nom)
}
