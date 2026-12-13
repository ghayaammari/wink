/**
 * Calcul de la disposition (positions + flèches) des nœuds de la roadmap, à
 * partir du graphe de dépendances (`depends_on`, exposé par
 * `RoadmapItemRead` — voir roadmap_service._dependencies_map côté backend).
 *
 * Fichier pur, sans dépendance React ni DOM : testable indépendamment du
 * rendu SVG. `computeGroupLayout` calcule la disposition en grille d'UN
 * groupe, consommée par RoadmapGraphCanvas (vue "Graphe", rendue dans les
 * cartes de phase repliables de GroupeNodes). La vue "Parcours" n'a pas
 * besoin de ce graphe : voir roadmapPhases.ts et roadmapRoadGeometry.ts.
 */
import type { RoadmapItemRead } from "../../api/roadmapApi"

// Dette technique assumée : le mode "sentier" (couches en lignes) n'est plus
// proposé dans l'interface depuis la vue "Parcours" (route) ; sa branche reste
// ici, inutilisée — à supprimer à la prochaine retouche de ce fichier.
export type GridViewMode = "graphe" | "sentier"
export type RoadmapViewMode = "parcours" | "graphe"

/**
 * Assigne à chaque nœud une "couche" = 1 + la couche max de ses dépendances
 * internes à `items`, puis regroupe les nœuds par couche. Un nœud sans
 * dépendance interne démarre en couche 0. Pas de détection de cycle :
 * déjà garantie côté seed (`seed_roadmap_nodes._validate_graph`, le graphe
 * est un DAG).
 */
function layerRows(items: RoadmapItemRead[]): RoadmapItemRead[][] {
  const idsInScope = new Set(items.map((item) => item.node_id))
  const byId = new Map(items.map((item) => [item.node_id, item]))
  const layers = new Map<string, number>()

  function layerOf(nodeId: string): number {
    const cached = layers.get(nodeId)
    if (cached !== undefined) return cached
    const item = byId.get(nodeId)
    const localDeps = (item?.depends_on ?? []).filter((depId) => idsInScope.has(depId))
    const layer = localDeps.length === 0 ? 0 : 1 + Math.max(...localDeps.map(layerOf))
    layers.set(nodeId, layer)
    return layer
  }

  items.forEach((item) => layerOf(item.node_id))

  const maxLayer = Math.max(0, ...items.map((item) => layers.get(item.node_id) ?? 0))
  const rows: RoadmapItemRead[][] = Array.from({ length: maxLayer + 1 }, () => [])
  // Ordre stable par `ordre` (les items arrivent déjà triés) au sein d'une
  // même couche.
  items.forEach((item) => rows[layers.get(item.node_id) ?? 0].push(item))
  return rows
}

// --- Vue en grille (Graphe / Sentier), une carte de phase à la fois ---

export interface NodePosition {
  nodeId: string
  x: number
  y: number
}

export interface Edge {
  from: string
  to: string
  path: string
}

export interface GroupLayout {
  positions: NodePosition[]
  edges: Edge[]
  width: number
  height: number
}

export const NODE_WIDTH = 200
export const NODE_HEIGHT = 64
const GAP_MAIN = 56 // écart entre couches (colonnes en mode "graphe", lignes en mode "sentier")
const GAP_CROSS = 20 // écart entre nœuds d'une même couche

function gridEdgePath(x1: number, y1: number, x2: number, y2: number, viewMode: GridViewMode): string {
  if (viewMode === "graphe") {
    const midX = (x1 + x2) / 2
    return `M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`
  }
  const midY = (y1 + y2) / 2
  return `M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`
}

/**
 * "graphe" : les couches avancent horizontalement (colonnes), les nœuds
 * d'une couche sont répartis verticalement.
 * "sentier" : les couches avancent verticalement (lignes), les nœuds d'une
 * couche sont répartis horizontalement.
 * Les dépendances vers un autre groupe ne sont jamais dessinées ici (elles
 * traversent une frontière de carte de phase) — le détail reste dans le
 * popup ("Étapes requises").
 */
export function computeGroupLayout(items: RoadmapItemRead[], viewMode: GridViewMode): GroupLayout {
  const rows = layerRows(items)
  const maxCross = Math.max(1, ...rows.map((row) => row.length))
  const crossSpan = maxCross * NODE_WIDTH + (maxCross - 1) * GAP_CROSS

  const positions: NodePosition[] = []
  const positionById = new Map<string, { x: number; y: number }>()

  rows.forEach((row, layerIndex) => {
    const rowSpan = row.length * NODE_WIDTH + (row.length - 1) * GAP_CROSS
    const offset = (crossSpan - rowSpan) / 2
    row.forEach((item, i) => {
      const cross = offset + i * (NODE_WIDTH + GAP_CROSS)
      const main = layerIndex * (NODE_HEIGHT + GAP_MAIN)
      const point = viewMode === "graphe" ? { x: main, y: cross } : { x: cross, y: main }
      positions.push({ nodeId: item.node_id, x: point.x, y: point.y })
      positionById.set(item.node_id, point)
    })
  })

  const idsInGroup = new Set(items.map((item) => item.node_id))
  const edges: Edge[] = []
  items.forEach((item) => {
    item.depends_on
      .filter((depId) => idsInGroup.has(depId))
      .forEach((depId) => {
        const from = positionById.get(depId)
        const to = positionById.get(item.node_id)
        if (!from || !to) return
        const x1 = from.x + (viewMode === "graphe" ? NODE_WIDTH : NODE_WIDTH / 2)
        const y1 = from.y + (viewMode === "graphe" ? NODE_HEIGHT / 2 : NODE_HEIGHT)
        const x2 = to.x + (viewMode === "graphe" ? 0 : NODE_WIDTH / 2)
        const y2 = to.y + (viewMode === "graphe" ? NODE_HEIGHT / 2 : 0)
        edges.push({ from: depId, to: item.node_id, path: gridEdgePath(x1, y1, x2, y2, viewMode) })
      })
  })

  const width = viewMode === "graphe" ? rows.length * (NODE_WIDTH + GAP_MAIN) - GAP_MAIN : crossSpan
  const height = viewMode === "graphe" ? crossSpan : rows.length * (NODE_HEIGHT + GAP_MAIN) - GAP_MAIN

  return { positions, edges, width: Math.max(width, NODE_WIDTH), height: Math.max(height, NODE_HEIGHT) }
}
