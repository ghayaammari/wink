/**
 * Service 1.1.17 — une famille d'anomalies (INT / OBS / LEG) : titre, aide, puis le tableau
 * d'écarts (OBS) et les cartes. Un en-tête d'endroit n'existe que s'il regroupe PLUSIEURS
 * anomalies (ex. 11 champs manquants au même endroit) ; une anomalie seule porte son lieu elle-même.
 */
import AuditAnomalieCard, { type AnomalieActions } from "./AuditAnomalieCard"
import AuditEcartsTable from "./AuditEcartsTable"
import { AFFICHER_VOIR_DANS_LE_DOCUMENT, FAMILLE_AIDE, FAMILLE_LABEL, idSection } from "./auditConstantes"
import type { SectionFamille } from "./auditGroupes"

export default function AuditSection({
  section,
  actions,
}: {
  section: SectionFamille
  actions: AnomalieActions
}) {
  const { famille, total, ecarts, groupes } = section
  return (
    <section id={idSection(famille)} className="flex scroll-mt-4 flex-col gap-3">
      <div>
        <h3 className="text-base font-semibold text-gray-900">
          {FAMILLE_LABEL[famille]} <span className="ml-1 text-sm font-normal text-gray-600">{total}</span>
        </h3>
        <p className="mt-0.5 text-sm leading-relaxed text-gray-600">{FAMILLE_AIDE[famille]}</p>
      </div>

      {ecarts.length > 0 && <AuditEcartsTable ecarts={ecarts} actions={actions} />}

      {groupes.map((g) =>
        g.anomalies.length === 1 ? (
          <AuditAnomalieCard key={g.cle} anomalie={g.anomalies[0]} actions={actions} avecLieu />
        ) : (
          <div key={g.cle} className="flex flex-col gap-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-gray-100 px-3 py-2">
              <span className="text-sm font-semibold text-gray-800">
                {g.libelle} <span className="font-normal text-gray-600">· {g.anomalies.length} points</span>
              </span>
              {AFFICHER_VOIR_DANS_LE_DOCUMENT && g.est_ouvrable && g.cible && (
                <button
                  type="button"
                  onClick={() => actions.onOuvrir(g.cible as string)}
                  className="text-xs font-semibold text-indigo-700 underline-offset-2 hover:underline"
                >
                  Voir dans le document
                </button>
              )}
            </div>
            {g.anomalies.map((a) => (
              <AuditAnomalieCard key={a.id} anomalie={a} actions={actions} avecLieu={false} />
            ))}
          </div>
        ),
      )}
    </section>
  )
}
