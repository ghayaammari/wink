/**
 * Service 1.1.17 — lecture pure de l'avancement d'une analyse (aucun JSX, testable seul).
 *
 * Les étapes viennent du serveur (`rapport.etapes`) : l'écran les affiche, il ne les déduit pas.
 * Règles de la spec : jamais de pourcentage inventé (compteurs réels seulement), et « terminé »
 * veut dire « l'étape a eu lieu », jamais « le document est bon ».
 */
import type { AuditEtape, AuditProgression } from "../../api/documentAuditApi"

/** Étapes sans appel au modèle : elles finissent en quelques secondes. */
const ETAPES_RAPIDES = ["lecture", "controles_rapides"]
const CODE_EXPLICATIONS = "explications"

export const DELAI_POLLING_RAPIDE_MS = 1500
/** Pendant les appels au modèle (plusieurs minutes), relire toutes les 1,5 s ne sert à rien. */
export const DELAI_POLLING_LLM_MS = 3000

/** Le nom d'une section dont l'étape n'a pas fini : « Obligations légales : vérification en cours ». */
export const SECTION_EN_ATTENTE: Record<string, string> = {
  "C-01": "Obligations légales",
  "C-11": "Cohérence du document (contradictions)",
}

const DETAIL_EN_ATTENTE: Record<string, string> = {
  "C-11": "Démarre après l'étape précédente",
  [CODE_EXPLICATIONS]: "Rédigées une fois les points trouvés",
}

export const estFinie = (e: AuditEtape) => e.statut === "termine" || e.statut === "echec"

export function etapeCourante(etapes: AuditEtape[] | undefined): AuditEtape | undefined {
  return etapes?.find((e) => e.statut === "en_cours" || e.statut === "en_pause")
}

/** Intervalle de relecture : rapide tant que seules les étapes sans modèle tournent. */
export function delaiPolling(etapes: AuditEtape[] | undefined): number {
  const courante = etapeCourante(etapes)
  if (courante && !ETAPES_RAPIDES.includes(courante.code)) return DELAI_POLLING_LLM_MS
  return DELAI_POLLING_RAPIDE_MS
}

/** Les étapes qui conditionnent une SECTION du rapport (C-01, C-11…) et n'ont pas fini : l'écran
 *  les montre en « vérification en cours », jamais comme une section vide ou absente. */
export function sectionsEnAttente(etapes: AuditEtape[] | undefined): AuditEtape[] {
  return (etapes ?? []).filter(
    (e) => !ETAPES_RAPIDES.includes(e.code) && e.code !== CODE_EXPLICATIONS && !estFinie(e),
  )
}

/** « étape 3 sur 5 » : jamais au-delà du total. */
export function numeroEtape(p: AuditProgression): number {
  return Math.min(p.terminees + 1, p.total)
}

export function pourcentageBarre(p: AuditProgression): number {
  return p.total > 0 ? Math.round((p.terminees / p.total) * 100) : 0
}

/** La ligne sous le nom d'une étape. `null` : rien à ajouter (le statut suffit). */
export function detailEtape(e: AuditEtape): string | null {
  if (e.statut === "en_attente") return DETAIL_EN_ATTENTE[e.code] ?? null
  if (e.statut === "echec") return "Cette vérification n'a pas pu être faite"
  if (e.statut === "termine") {
    if (e.nb_anomalies === null || e.nb_anomalies === undefined) return null
    // « Aucun point relevé » n'est pas « conforme » : on décrit ce qui s'est passé.
    return e.nb_anomalies === 0
      ? "Aucun point relevé"
      : `${e.nb_anomalies} point${e.nb_anomalies > 1 ? "s" : ""} à vérifier`
  }
  if (e.total) return `Parties examinées : ${e.fait ?? 0} sur ${e.total}`
  return null
}

export const BADGE_ETAPE: Record<AuditEtape["statut"], string> = {
  en_attente: "En attente",
  en_cours: "En cours",
  en_pause: "En pause",
  termine: "Terminé",
  echec: "Non faite",
}
