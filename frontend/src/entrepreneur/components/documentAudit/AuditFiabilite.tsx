/**
 * Service 1.1.17 — « d'où vient ce constat et peut-on s'y fier ? », en mots simples.
 * Règle 3 de la spec : `source` et `confiance` sont toujours visibles. Un constat du modèle est un
 * jugement à confirmer ; un constat du code est une comparaison exacte.
 */
import type { AuditAnomalie } from "../../api/documentAuditApi"
import { CONFIANCE_LABEL } from "./auditConstantes"

export default function AuditFiabilite({ anomalie }: { anomalie: AuditAnomalie }) {
  const confiance = CONFIANCE_LABEL[anomalie.confiance] ?? anomalie.confiance
  const aConfirmer = !!anomalie.a_confirmer
  return (
    <p className={`flex flex-wrap items-center gap-x-2 text-xs ${aConfirmer ? "text-amber-800" : "text-green-800"}`}>
      <span
        aria-hidden="true"
        className={`inline-block h-2 w-2 rounded-full ${aConfirmer ? "bg-amber-500" : "bg-green-600"}`}
      />
      <span>
        {aConfirmer ? "À confirmer par vous — détecté par une analyse automatique" : "Vérifié automatiquement par comparaison"}
      </span>
      <span className="text-gray-600">· {confiance}</span>
    </p>
  )
}
