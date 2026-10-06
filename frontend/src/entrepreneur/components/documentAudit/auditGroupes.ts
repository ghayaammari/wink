/**
 * Service 1.1.17 — regroupement pur des anomalies pour l'affichage (aucun JSX, testable seul).
 */
import type { AuditAnomalie, AuditFamille } from "../../api/documentAuditApi"
import { ORDRE_FAMILLE, ORDRE_GRAVITE } from "./auditConstantes"

export interface GroupeCible {
  cle: string
  libelle: string
  cible: string | null
  est_ouvrable: boolean
  anomalies: AuditAnomalie[]
}

export interface SectionFamille {
  famille: AuditFamille
  total: number
  /** OBS : les écarts « valeur du document / valeur du projet », présentés en tableau. */
  ecarts: AuditAnomalie[]
  /** Tout le reste, regroupé par endroit du document. */
  groupes: GroupeCible[]
}

const rang = (a: AuditAnomalie) => ORDRE_GRAVITE.indexOf(a.gravite)

/** Un écart est comparable en deux colonnes seulement s'il a LES DEUX valeurs. Une anomalie OBS
 *  sans valeur du projet (ex. associé absent du profil) reste une carte : un tableau à cellule
 *  vide ferait croire à une valeur manquante. */
export function estEcart(a: AuditAnomalie): boolean {
  return a.famille === "OBS" && !!a.valeur_actuelle && !!a.valeur_vivante
}

function grouperParCible(anomalies: AuditAnomalie[]): GroupeCible[] {
  const groupes = new Map<string, GroupeCible>()
  for (const a of anomalies) {
    const cle = a.cible ?? "(sans cible)"
    let g = groupes.get(cle)
    if (!g) {
      g = { cle, libelle: a.cible_libelle ?? cle, cible: a.cible, est_ouvrable: false, anomalies: [] }
      groupes.set(cle, g)
    }
    g.anomalies.push(a)
    g.est_ouvrable = g.est_ouvrable || a.est_ouvrable
  }
  const pire = (g: GroupeCible) => Math.min(...g.anomalies.map(rang))
  return [...groupes.values()]
    .map((g) => ({ ...g, anomalies: [...g.anomalies].sort((x, y) => rang(x) - rang(y)) }))
    .sort((a, b) => pire(a) - pire(b) || a.libelle.localeCompare(b.libelle, "fr"))
}

/** Une section par famille qui a des anomalies. Une famille vide n'est PAS affichée : « rien dans
 *  cette section » serait un verdict, alors que les limites disent déjà ce qui a tourné. */
export function grouperParFamille(anomalies: AuditAnomalie[]): SectionFamille[] {
  return ORDRE_FAMILLE.flatMap((famille) => {
    const deLaFamille = anomalies.filter((a) => a.famille === famille)
    if (deLaFamille.length === 0) return []
    const ecarts = deLaFamille.filter(estEcart).sort((a, b) => rang(a) - rang(b))
    const autres = deLaFamille.filter((a) => !estEcart(a))
    return [{ famille, total: deLaFamille.length, ecarts, groupes: grouperParCible(autres) }]
  })
}
