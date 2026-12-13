/**
 * Service 1.1.17 — écarts « document / projet » (famille OBS) en tableau : une ligne par
 * information, deux colonnes à comparer d'un coup d'œil, au lieu d'une grande carte par champ.
 */
import type { AuditAnomalie } from "../../api/documentAuditApi"
import AuditFiabilite from "./AuditFiabilite"
import AuditSignalement from "./AuditSignalement"
import { Etiquette, ZoneAction, type AnomalieActions } from "./AuditAnomalieCard"
import { AFFICHER_VOIR_DANS_LE_DOCUMENT, GRAVITE_LABEL, GRAVITE_STYLE } from "./auditConstantes"

const COLONNES = "sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)_auto]"

function Ligne({ anomalie, actions }: { anomalie: AuditAnomalie; actions: AnomalieActions }) {
  return (
    <li className="flex flex-col gap-3 border-b border-gray-100 px-4 py-3 last:border-b-0">
      <div className={`grid items-center gap-x-4 gap-y-1 ${COLONNES}`}>
        <div className="flex flex-col gap-1">
          <span className="flex flex-wrap items-center gap-2 text-sm font-semibold text-gray-900">
            <span className={`rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${GRAVITE_STYLE[anomalie.gravite]}`}>
              {GRAVITE_LABEL[anomalie.gravite]}
            </span>
            {anomalie.message_court}
          </span>
          {anomalie.cible_libelle && <span className="text-xs text-gray-600">{anomalie.cible_libelle}</span>}
        </div>
        <div className="text-sm">
          <span className="block text-[11px] font-semibold uppercase tracking-wide text-gray-600 sm:hidden">Dans le document</span>
          <span className="break-words text-gray-900">{anomalie.valeur_actuelle}</span>
        </div>
        <div className="text-sm">
          <span className="block text-[11px] font-semibold uppercase tracking-wide text-gray-600 sm:hidden">Dans votre projet</span>
          <span className="break-words font-semibold text-amber-800">{anomalie.valeur_vivante}</span>
        </div>
        <div className="sm:text-right">
          {AFFICHER_VOIR_DANS_LE_DOCUMENT && anomalie.est_ouvrable && anomalie.cible && (
            <button
              type="button"
              onClick={() => actions.onOuvrir(anomalie.cible as string)}
              className="text-xs font-semibold text-indigo-700 underline-offset-2 hover:underline"
            >
              Voir dans le document
            </button>
          )}
        </div>
      </div>
      <ZoneAction anomalie={anomalie} sansQueFaire />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <AuditFiabilite anomalie={anomalie} />
        <AuditSignalement anomalie={anomalie} onSignaler={actions.onSignaler} onAnnuler={actions.onAnnuler} />
      </div>
    </li>
  )
}

export default function AuditEcartsTable({
  ecarts,
  actions,
}: {
  ecarts: AuditAnomalie[]
  actions: AnomalieActions
}) {
  // « Que faire » est le même geste pour tout le tableau : écrit une fois, pas par ligne.
  const queFaire = ecarts.find((a) => a.que_faire)?.que_faire
  return (
    <div className="overflow-hidden rounded-xl border border-gray-200 bg-white">
      <div className={`hidden gap-x-4 border-b border-gray-200 bg-gray-50 px-4 py-2.5 sm:grid ${COLONNES}`}>
        <Etiquette>Information</Etiquette>
        <Etiquette>Dans le document</Etiquette>
        <Etiquette>Dans votre projet</Etiquette>
        <span />
      </div>
      <ul>
        {ecarts.map((a) => (
          <Ligne key={a.id} anomalie={a} actions={actions} />
        ))}
      </ul>
      {queFaire && (
        <div className="border-t border-gray-200 bg-gray-50 px-4 py-3">
          <Etiquette>Que faire</Etiquette>
          <p className="mt-0.5 text-sm leading-relaxed text-gray-800">{queFaire}</p>
        </div>
      )}
    </div>
  )
}
