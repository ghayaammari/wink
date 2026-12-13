/**
 * Service 1.1.17 — une anomalie, en carte. Ordre de lecture fixe : ce qui est signalé, la preuve,
 * que faire, puis (repliés) le pourquoi et la piste de correction.
 */
import type { AuditAnomalie } from "../../api/documentAuditApi"
import AuditFiabilite from "./AuditFiabilite"
import AuditSignalement from "./AuditSignalement"
import { AFFICHER_VOIR_DANS_LE_DOCUMENT, GRAVITE_LABEL, GRAVITE_STYLE } from "./auditConstantes"

export interface AnomalieActions {
  onOuvrir: (cible: string) => void
  onSignaler: (anomalieId: string, motif: string | null) => Promise<void>
  onAnnuler: (anomalieId: string) => Promise<void>
}

export function Etiquette({ children }: { children: string }) {
  return <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-600">{children}</p>
}

function Replie({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <details className="group">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 text-sm font-medium text-indigo-700 [&::-webkit-details-marker]:hidden">
        <span aria-hidden="true" className="text-xs transition group-open:rotate-90">
          ▸
        </span>
        {titre}
      </summary>
      <div className="mt-2 rounded-lg bg-gray-50 p-3 text-sm leading-relaxed text-gray-700">{children}</div>
    </details>
  )
}

/** Pourquoi / que faire / pistes : partagé avec le tableau d'écarts. */
export function ZoneAction({ anomalie, sansQueFaire }: { anomalie: AuditAnomalie; sansQueFaire?: boolean }) {
  const proposition = anomalie.correction_proposee || anomalie.reformulation_proposee
  const pourquoiDemande = anomalie.pourquoi_demande
  const queFaire = sansQueFaire ? null : anomalie.que_faire
  return (
    <>
      {(pourquoiDemande || queFaire) && (
        <div className={`grid gap-3 ${pourquoiDemande && queFaire ? "sm:grid-cols-2" : ""}`}>
          {pourquoiDemande && (
            <div>
              <Etiquette>Pourquoi c'est demandé</Etiquette>
              <p className="mt-0.5 text-sm leading-relaxed text-gray-800">{pourquoiDemande}</p>
            </div>
          )}
          {queFaire && (
            <div>
              <Etiquette>Que faire</Etiquette>
              <p className="mt-0.5 text-sm leading-relaxed text-gray-800">{queFaire}</p>
            </div>
          )}
        </div>
      )}
      {!pourquoiDemande && anomalie.base_legale && (
        <p className="text-sm text-gray-800">
          <span className="font-medium">Base légale : </span>
          {anomalie.base_legale}
        </p>
      )}
      {anomalie.explication && (
        <Replie titre="Pourquoi c'est un problème">{anomalie.explication}</Replie>
      )}
      {(proposition || anomalie.regle_resolution) && (
        <Replie titre="Voir une piste de correction">
          {anomalie.regle_resolution && <p>{anomalie.regle_resolution}</p>}
          {proposition && <p className="whitespace-pre-line">{proposition}</p>}
          <p className="mt-2 text-xs italic text-gray-600">Simple suggestion : rien n'est modifié dans votre document.</p>
        </Replie>
      )}
    </>
  )
}

function Preuves({ anomalie, onOuvrir }: { anomalie: AuditAnomalie; onOuvrir: (cible: string) => void }) {
  const passages = anomalie.preuves
  if (!passages || passages.length === 0) return null
  return (
    <>
      <div className="grid gap-2.5 sm:grid-cols-2">
        {passages.map((b, i) => (
          <div key={`${b.cible ?? b.libelle}-${i}`} className="flex flex-col gap-1.5 rounded-lg border border-gray-200 bg-gray-50 p-3">
            <span className="text-xs font-semibold text-gray-800">{b.libelle}</span>
            {b.citation && <span className="text-sm leading-relaxed text-gray-800">{b.citation}</span>}
            {AFFICHER_VOIR_DANS_LE_DOCUMENT && b.est_ouvrable && b.cible && (
              <button
                type="button"
                onClick={() => onOuvrir(b.cible as string)}
                className="self-start text-xs font-semibold text-indigo-700 underline-offset-2 hover:underline"
              >
                Voir dans le document
              </button>
            )}
          </div>
        ))}
      </div>
      {anomalie.notes_restantes && anomalie.notes_restantes.length > 0 && (
        <ul className="list-inside list-disc text-xs text-gray-700">
          {anomalie.notes_restantes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </>
  )
}

export default function AuditAnomalieCard({
  anomalie,
  actions,
  avecLieu,
}: {
  anomalie: AuditAnomalie
  actions: AnomalieActions
  /** Vrai quand la carte est seule pour son endroit : le lieu n'est alors porté par aucun en-tête. */
  avecLieu: boolean
}) {
  const aPreuves = (anomalie.preuves?.length ?? 0) > 0
  const { valeur_actuelle: doc, valeur_vivante: projet } = anomalie
  return (
    <article className="flex flex-col gap-3 rounded-xl border border-gray-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2.5">
        <span className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold ${GRAVITE_STYLE[anomalie.gravite]}`}>
          {GRAVITE_LABEL[anomalie.gravite]}
        </span>
        <h4 className="text-[15px] font-semibold text-gray-900">{anomalie.message_court}</h4>
      </div>

      {avecLieu && !aPreuves && anomalie.cible && (
        <p className="flex flex-wrap items-center gap-2 text-sm text-gray-700">
          <span>{anomalie.cible_libelle ?? anomalie.cible}</span>
          {AFFICHER_VOIR_DANS_LE_DOCUMENT && anomalie.est_ouvrable && (
            <button
              type="button"
              onClick={() => actions.onOuvrir(anomalie.cible as string)}
              className="text-xs font-semibold text-indigo-700 underline-offset-2 hover:underline"
            >
              Voir dans le document
            </button>
          )}
        </p>
      )}

      {aPreuves ? (
        <Preuves anomalie={anomalie} onOuvrir={actions.onOuvrir} />
      ) : (
        <>
          <p className="text-sm leading-relaxed text-gray-800">{anomalie.message}</p>
          {(doc || projet) && (
            <dl className="grid gap-2 text-sm sm:grid-cols-2">
              {doc && (
                <div className="rounded-lg border border-gray-200 px-3 py-2">
                  <dt className="text-[11px] font-semibold uppercase tracking-wide text-gray-600">Dans le document</dt>
                  <dd className="mt-0.5 break-words text-gray-900">{doc}</dd>
                </div>
              )}
              {projet && (
                <div className="rounded-lg border border-gray-200 px-3 py-2">
                  <dt className="text-[11px] font-semibold uppercase tracking-wide text-gray-600">Dans votre projet</dt>
                  <dd className="mt-0.5 break-words text-gray-900">{projet}</dd>
                </div>
              )}
            </dl>
          )}
          {anomalie.notes && anomalie.notes.length > 0 && (
            <ul className="list-inside list-disc text-xs text-gray-700">
              {anomalie.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
        </>
      )}

      {anomalie.incertitude && <p className="text-xs italic text-gray-700">{anomalie.incertitude}</p>}

      <ZoneAction anomalie={anomalie} />

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-100 pt-3">
        <AuditFiabilite anomalie={anomalie} />
        <AuditSignalement anomalie={anomalie} onSignaler={actions.onSignaler} onAnnuler={actions.onAnnuler} />
      </div>
    </article>
  )
}
