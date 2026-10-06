/**
 * Service 1.1.17 — ce que l'analyse n'a pas pu vérifier (en mots simples), puis la liste des
 * vérifications effectuées, sans codes techniques. Le périmètre est affiché même quand tout va
 * bien : c'est ce qui distingue « rien trouvé » de « n'a pas pu regarder ».
 */
import type { AuditPerimetreEntry } from "../../api/documentAuditApi"

function resultat(e: AuditPerimetreEntry): { texte: string; classe: string } {
  if (e.statut === "non_effectue") return { texte: "non effectuée", classe: "text-amber-800" }
  if (e.statut === "avec_anomalies")
    return { texte: `${e.nb_anomalies} point${e.nb_anomalies > 1 ? "s" : ""}`, classe: "text-amber-800" }
  if (e.limite) return { texte: "limitée", classe: "text-gray-700" }
  return { texte: "rien trouvé", classe: "text-green-800" }
}

export default function AuditLimites({
  perimetre,
  messageStatut,
}: {
  perimetre: AuditPerimetreEntry[]
  messageStatut: string | null
}) {
  const avecLimite = perimetre.filter((e) => !!e.limite)
  if (perimetre.length === 0) return null
  return (
    <section id="audit-limites" className="flex scroll-mt-4 flex-col gap-3">
      {avecLimite.length > 0 && (
        <>
          <div>
            <h3 className="text-base font-semibold text-gray-900">Les limites de cette analyse</h3>
            <p className="mt-0.5 text-sm text-gray-600">
              À garder en tête : l'absence d'un point ne veut pas dire que cette partie est correcte.
            </p>
          </div>
          {messageStatut && <p className="text-sm leading-relaxed text-gray-800">{messageStatut}</p>}
          <ul className="rounded-xl border border-gray-200 bg-white">
            {avecLimite.map((e) => (
              <li key={e.code_controle} className="border-b border-gray-100 px-4 py-3 text-sm leading-relaxed text-gray-800 last:border-b-0">
                <span className="font-semibold">{e.libelle}.</span> {e.limite}
              </li>
            ))}
          </ul>
        </>
      )}

      <details className="group rounded-xl border border-gray-200 bg-white">
        <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm font-semibold text-gray-800 [&::-webkit-details-marker]:hidden">
          <span aria-hidden="true" className="text-xs transition group-open:rotate-90">
            ▸
          </span>
          Voir les {perimetre.length} vérification{perimetre.length > 1 ? "s" : ""} effectuée
          {perimetre.length > 1 ? "s" : ""}
        </summary>
        <ul className="grid gap-x-6 gap-y-1.5 px-4 pb-4 text-sm sm:grid-cols-2">
          {perimetre.map((e) => {
            const r = resultat(e)
            return (
              <li key={e.code_controle} className="flex justify-between gap-3 text-gray-800">
                <span>{e.libelle}</span>
                <span className={`shrink-0 ${r.classe}`}>{r.texte}</span>
              </li>
            )
          })}
        </ul>
      </details>
    </section>
  )
}
