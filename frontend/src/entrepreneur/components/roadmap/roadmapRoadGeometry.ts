/**
 * Géométrie de la route sinueuse de la vue "Parcours" (grand écran) : une
 * vague à N virages, un par phase, dans un repère fixe (viewBox) que le SVG
 * met à l'échelle de la largeur disponible. Fichier pur : le nombre de phases
 * vient des données (5 aujourd'hui), pas d'un tracé figé — une 6e phase
 * donnerait juste un virage de plus.
 */

export const ROAD_VIEWBOX = { width: 1000, height: 440 } as const

const Y_LOW = 300
const Y_HIGH = 140
/** La route dépasse le cadre de chaque côté pour donner l'impression de continuer. */
const OVERSHOOT = 60

export interface RoadStop {
  x: number
  y: number
  /** Virages hauts : le titre se place au-dessus (à l'extérieur du virage), sinon dessous. */
  labelAbove: boolean
}

export interface RoadGeometry {
  stops: RoadStop[]
  /** Attribut `d` du tracé de la route. */
  d: string
  startX: number
  endX: number
  /** Écart horizontal entre deux virages consécutifs. */
  step: number
}

export function computeRoadGeometry(count: number): RoadGeometry {
  const { width } = ROAD_VIEWBOX
  const startX = -OVERSHOOT
  const endX = width + OVERSHOOT
  if (count <= 0) return { stops: [], d: "", startX, endX, step: width }

  const step = width / count
  const stops: RoadStop[] = Array.from({ length: count }, (_, index) => ({
    x: step * (index + 0.5),
    y: index % 2 === 0 ? Y_LOW : Y_HIGH,
    labelAbove: index % 2 === 1,
  }))

  let d = `M ${startX} ${stops[0].y} L ${stops[0].x} ${stops[0].y}`
  for (let i = 1; i < stops.length; i++) {
    const previous = stops[i - 1]
    const current = stops[i]
    const middleX = (previous.x + current.x) / 2
    // Tangentes horizontales aux deux bouts : enchaînement en "S" lisse.
    d += ` C ${middleX} ${previous.y}, ${middleX} ${current.y}, ${current.x} ${current.y}`
  }
  const last = stops[stops.length - 1]
  d += ` L ${endX} ${last.y}`

  return { stops, d, startX, endX, step }
}
