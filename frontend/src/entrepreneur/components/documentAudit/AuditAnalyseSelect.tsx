/**
 * Service 1.1.17 — choix de l'analyse affichée. Un menu dans l'en-tête plutôt qu'un bloc en tête
 * de page : les analyses précédentes se consultent rarement. Chaque analyse est désignée par SON
 * identifiant (pas par la version du document : plusieurs analyses peuvent porter sur la même).
 */
import type { AuditHistorique } from "../../api/documentAuditApi"

export function formaterDate(iso: string, court = false): string {
  const d = new Date(iso)
  return court
    ? d.toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleString("fr-FR", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" })
}

export default function AuditAnalyseSelect({
  entrees,
  analyseAffichee,
  onChoisir,
}: {
  entrees: AuditHistorique[]
  analyseAffichee: string
  onChoisir: (analyseId: string) => void
}) {
  if (entrees.length <= 1) return null
  return (
    <label className="flex items-center gap-2 text-sm text-gray-700">
      <span className="sr-only sm:not-sr-only">Analyse du</span>
      <select
        value={analyseAffichee}
        onChange={(e) => onChoisir(e.target.value)}
        className="rounded-lg border border-gray-300 bg-white px-2.5 py-2 text-sm text-gray-800 focus:border-indigo-400 focus:outline-none"
      >
        {entrees.map((e, i) => (
          <option key={e.id} value={e.id}>
            {formaterDate(e.analyse_le, true)}
            {i === 0 ? " (dernière)" : ""}
          </option>
        ))}
      </select>
    </label>
  )
}
