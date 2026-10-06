/**
 * Service 1.1.17 — le bouton d'analyse d'une ligne du coffre-fort. Un seul bouton, trois libellés :
 * « Analyser » (jamais analysé), « Analyse en cours · n/5 » (avec le cercle), « Voir l'analyse ».
 * Il mène toujours à la même page : c'est elle qui affiche l'avancement.
 */
import type { ReactNode } from "react"
import { Link } from "react-router-dom"
import type { AuditDernier } from "../../api/documentAuditApi"
import { numeroEtape } from "./auditEtapes"

const BASE = "flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition"

export default function AuditBoutonAnalyse({
  documentId,
  dernier,
  icone,
}: {
  documentId: string
  dernier: AuditDernier | undefined
  icone: ReactNode
}) {
  const to = `/entrepreneur/mon-projet/coffre-fort/${documentId}/analyse`

  if (dernier?.statut === "en_cours") {
    const { progression } = dernier
    const libelle =
      progression.total > 0
        ? `Analyse en cours · ${numeroEtape(progression)}/${progression.total}`
        : "Analyse en cours"
    return (
      <Link
        to={to}
        title="Voir l'avancement de l'analyse"
        className={`${BASE} border-indigo-200 bg-indigo-50 text-indigo-700 hover:border-indigo-300`}
      >
        <span
          aria-hidden="true"
          className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-indigo-200 border-t-indigo-600"
        />
        <span className="hidden sm:inline">{libelle}</span>
        <span className="sr-only sm:hidden">{libelle}</span>
      </Link>
    )
  }

  if (dernier) {
    const points = dernier.nb_points > 0 ? ` · ${dernier.nb_points} point${dernier.nb_points > 1 ? "s" : ""}` : ""
    return (
      <Link
        to={to}
        title="Voir l'analyse de ce document"
        className={`${BASE} border-gray-200 text-gray-600 hover:border-indigo-300 hover:text-indigo-600`}
      >
        {icone}
        <span className="hidden sm:inline">{`Voir l'analyse${points}`}</span>
      </Link>
    )
  }

  return (
    <Link
      to={to}
      title="Analyser ce document"
      className={`${BASE} border-gray-200 text-gray-500 hover:border-indigo-300 hover:text-indigo-600`}
    >
      {icone}
      <span className="hidden sm:inline">Analyser</span>
    </Link>
  )
}
