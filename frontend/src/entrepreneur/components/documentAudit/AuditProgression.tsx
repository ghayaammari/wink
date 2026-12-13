/**
 * Service 1.1.17 — bloc d'avancement d'une analyse en cours : une phrase d'état, une barre
 * (étapes terminées / étapes prévues, jamais un pourcentage inventé), puis la liste des étapes avec
 * le résultat de celles qui ont fini. Lit uniquement ce que le serveur renvoie : l'état survit à un
 * changement de page parce qu'il ne vit pas ici.
 *
 * Un rapport sans étapes (écrit avant cette fonction) n'affiche que la phrase d'état.
 */
import type { AuditEtape, AuditReport } from "../../api/documentAuditApi"
import { BADGE_ETAPE, detailEtape, numeroEtape, pourcentageBarre } from "./auditEtapes"

function Rond({ statut }: { statut: AuditEtape["statut"] }) {
  const base = "mt-0.5 h-[18px] w-[18px] shrink-0 rounded-full"
  if (statut === "en_cours")
    return <span aria-hidden="true" className={`${base} animate-spin border-[2.5px] border-indigo-200 border-t-indigo-600`} />
  if (statut === "en_pause")
    return <span aria-hidden="true" className={`${base} animate-spin border-[2.5px] border-amber-200 border-t-amber-600`} />
  if (statut === "termine")
    return (
      <span aria-hidden="true" className={`${base} flex items-center justify-center bg-green-600 text-white`}>
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 12l5 5 9-10" />
        </svg>
      </span>
    )
  if (statut === "echec")
    return (
      <span aria-hidden="true" className={`${base} flex items-center justify-center bg-gray-400 text-white`}>
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </span>
    )
  return <span aria-hidden="true" className={`${base} border-2 border-gray-300`} />
}

const COULEUR_BADGE: Record<AuditEtape["statut"], string> = {
  en_attente: "text-gray-400",
  en_cours: "text-indigo-700",
  en_pause: "text-amber-700",
  termine: "text-green-800",
  echec: "text-gray-500",
}

export default function AuditProgression({ rapport }: { rapport: AuditReport }) {
  const etapes = rapport.etapes ?? []
  const progression = rapport.progression
  const enPause = !!rapport.message_pause
  const aDesEtapes = etapes.length > 0 && !!progression && progression.total > 0

  const cadre = enPause ? "border-amber-300 bg-amber-50" : "border-indigo-200 bg-indigo-50"
  const titre = enPause ? "text-amber-900" : "text-indigo-950"
  const texte = enPause ? "text-amber-900" : "text-indigo-900"

  return (
    <section aria-labelledby="audit-progression-titre" className="flex flex-col gap-5">
      <div role="status" aria-live="polite" className={`flex flex-col gap-3.5 rounded-2xl border px-5 py-4 ${cadre}`}>
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className={`h-[26px] w-[26px] shrink-0 animate-spin rounded-full border-[3px] ${
              enPause ? "border-amber-200 border-t-amber-600" : "border-indigo-200 border-t-indigo-600"
            }`}
          />
          <div>
            <h2 id="audit-progression-titre" className={`text-lg font-semibold ${titre}`}>
              {aDesEtapes
                ? `${enPause ? "En pause, reprise automatique" : "Analyse en cours"} · étape ${numeroEtape(progression)} sur ${progression.total}`
                : "Analyse en cours"}
            </h2>
            <p className={`mt-0.5 text-sm leading-relaxed ${texte}`}>
              {rapport.message_pause ??
                "Vous pouvez quitter cette page : l'analyse continue sur nos serveurs. Revenez quand vous voulez, vous retrouverez l'avancement."}
            </p>
          </div>
        </div>
        {aDesEtapes && (
          <div>
            <div
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={progression.total}
              aria-valuenow={progression.terminees}
              aria-label="Étapes terminées"
              className={`h-2 overflow-hidden rounded-full ${enPause ? "bg-amber-100" : "bg-indigo-100"}`}
            >
              <div
                className={`h-full rounded-full transition-all duration-500 ${enPause ? "bg-amber-500" : "bg-indigo-600"}`}
                style={{ width: `${pourcentageBarre(progression)}%` }}
              />
            </div>
            <p className="mt-1.5 text-xs text-gray-600">
              Étapes terminées : {progression.terminees} sur {progression.total} · la durée dépend de la longueur
              du document (en général quelques minutes)
            </p>
          </div>
        )}
      </div>

      {aDesEtapes && (
        <div>
          <h3 className="mb-2 text-[15px] font-semibold text-gray-900">Avancement</h3>
          <ol className="border-b border-gray-200">
            {etapes.map((e) => {
              const detail = detailEtape(e)
              const active = e.statut === "en_cours" || e.statut === "en_pause"
              return (
                <li
                  key={e.code}
                  aria-current={active ? "step" : undefined}
                  className={`flex items-start gap-3 border-t border-gray-200 py-3 ${active ? "bg-indigo-50/40" : ""}`}
                >
                  <Rond statut={e.statut} />
                  <div className="min-w-0 flex-1">
                    <p className={`text-sm font-semibold ${e.statut === "en_attente" ? "text-gray-500" : "text-gray-900"}`}>
                      {e.libelle}
                    </p>
                    {detail && <p className="mt-0.5 text-xs text-gray-600">{detail}</p>}
                    {active && e.total ? (
                      <div className="mt-2 h-[5px] max-w-sm overflow-hidden rounded-full bg-gray-200">
                        <div
                          className={`h-full ${e.statut === "en_pause" ? "bg-amber-400" : "bg-indigo-400"}`}
                          style={{ width: `${Math.round(((e.fait ?? 0) / e.total) * 100)}%` }}
                        />
                      </div>
                    ) : null}
                  </div>
                  <span className={`shrink-0 text-xs ${COULEUR_BADGE[e.statut]}`}>{BADGE_ETAPE[e.statut]}</span>
                </li>
              )
            })}
          </ol>
        </div>
      )}
    </section>
  )
}
