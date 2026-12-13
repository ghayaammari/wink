/**
 * Service 1.1.17 — pendant l'analyse, les sections dont la vérification n'a pas fini.
 *
 * Une section absente se lirait « rien à signaler » : c'est le faux silence que la spec interdit.
 * On montre donc chaque vérification en attente ou en cours, avec les mots « pas encore vérifiée »
 * ou « en cours », jamais un état vide.
 */
import type { AuditEtape } from "../../api/documentAuditApi"
import { SECTION_EN_ATTENTE } from "./auditEtapes"

export default function AuditSectionsEnAttente({ etapes }: { etapes: AuditEtape[] }) {
  if (etapes.length === 0) return null
  return (
    <div className="flex flex-col gap-3">
      {etapes.map((e) => {
        const nom = SECTION_EN_ATTENTE[e.code] ?? e.libelle
        const enCours = e.statut === "en_cours" || e.statut === "en_pause"
        return enCours ? (
          <div
            key={e.code}
            className="flex items-center gap-3 rounded-xl border border-dashed border-indigo-300 bg-indigo-50/40 px-4 py-3.5"
          >
            <span
              aria-hidden="true"
              className="h-[18px] w-[18px] shrink-0 animate-spin rounded-full border-[2.5px] border-indigo-200 border-t-indigo-600"
            />
            <div>
              <p className="text-sm font-semibold text-indigo-950">{nom} : vérification en cours</p>
              <p className="mt-0.5 text-xs text-gray-600">Ne concluez rien sur cette partie avant la fin.</p>
            </div>
          </div>
        ) : (
          <div key={e.code} className="flex items-center gap-3 rounded-xl border border-dashed border-gray-300 px-4 py-3.5">
            <span aria-hidden="true" className="h-[18px] w-[18px] shrink-0 rounded-full border-2 border-gray-300" />
            <p className="text-sm font-semibold text-gray-500">{nom} : pas encore vérifiée</p>
          </div>
        )
      })}
    </div>
  )
}
