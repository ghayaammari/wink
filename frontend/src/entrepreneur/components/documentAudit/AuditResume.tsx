/**
 * Service 1.1.17 — le résumé en tête de page : combien de points, dans quelle famille, et surtout
 * si l'analyse est partielle. Aucun verdict : jamais « conforme », jamais de score.
 */
import type { AuditReport } from "../../api/documentAuditApi"
import { defiler, familleResume, FAMILLE_LABEL, idSection } from "./auditConstantes"
import type { SectionFamille } from "./auditGroupes"

export default function AuditResume({
  rapport,
  sections,
  nbLimites,
}: {
  rapport: AuditReport
  sections: SectionFamille[]
  nbLimites: number
}) {
  const n = rapport.anomalies.length
  const nonEffectuees = rapport.controles_non_effectues.length
  return (
    <section className="flex flex-col gap-4">
      {n > 0 ? (
        <div>
          <h2 className="text-2xl font-semibold text-gray-900">
            {n} point{n > 1 ? "s" : ""} à vérifier
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-700">
            Ces points viennent d'une analyse automatique. Ils ne disent pas que votre document est faux : ils vous
            indiquent où regarder.
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-gray-200 p-4">
          <h2 className="text-lg font-semibold text-gray-900">Aucun point signalé</h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-700">
            Cela ne veut pas dire que le document est conforme :{" "}
            {rapport.controles_non_effectues.length > 0
              ? `${rapport.controles_non_effectues.length} vérification(s) n'ont pas pu être faites.`
              : nbLimites > 0
                ? "certaines vérifications ont des limites (voir les limites ci-dessous)."
                : "seulement que les vérifications effectuées n'ont rien trouvé."}
          </p>
        </div>
      )}

      {sections.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-3">
          {sections.map((s) => (
            <button
              key={s.famille}
              type="button"
              onClick={() => defiler(idSection(s.famille))}
              className="flex flex-col items-start gap-1 rounded-xl border border-gray-200 bg-white p-4 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"
            >
              <span className="text-3xl font-bold leading-none text-amber-800">{s.total}</span>
              <span className="text-sm font-semibold text-gray-900">{familleResume(s.famille, s.total)}</span>
              <span className="text-xs text-gray-600">{FAMILLE_LABEL[s.famille]}</span>
            </button>
          ))}
        </div>
      )}

      {nbLimites > 0 && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 ${
            nonEffectuees > 0 ? "border-amber-300 bg-amber-50" : "border-gray-200 bg-gray-50"
          }`}
        >
          <p className={`text-sm leading-relaxed ${nonEffectuees > 0 ? "text-amber-900" : "text-gray-800"}`}>
            {nonEffectuees > 0 ? (
              <>
                <span className="font-semibold">L'analyse est partielle.</span> {nonEffectuees} vérification
                {nonEffectuees > 1 ? "s" : ""} n'{nonEffectuees > 1 ? "ont" : "a"} pas pu être faite
                {nonEffectuees > 1 ? "s" : ""}.
              </>
            ) : (
              <>
                <span className="font-semibold">L'analyse est terminée.</span> {nbLimites} vérification
                {nbLimites > 1 ? "s" : ""} {nbLimites > 1 ? "ont" : "a"} des limites : elle
                {nbLimites > 1 ? "s" : ""} ne couvre{nbLimites > 1 ? "nt" : ""} pas tout le document.
              </>
            )}
          </p>
          <button
            type="button"
            onClick={() => defiler("audit-limites")}
            className={`text-sm font-semibold underline underline-offset-2 ${
              nonEffectuees > 0 ? "text-amber-900" : "text-gray-800"
            }`}
          >
            Voir les limites
          </button>
        </div>
      )}
    </section>
  )
}
