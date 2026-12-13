import { Fragment, useState, type ReactNode } from "react"

/**
 * Service 1.1.17 — Coffre-fort : liste d'un type de document, repliée au-delà des N plus récents.
 *
 * Ne s'occupe que du repli : le rendu d'une ligne reste à la page (`renderDocument`). Le tri est celui
 * reçu (le plus récent d'abord) : les documents visibles sont donc toujours les plus récents.
 * L'état déplié vit ici, par type : il est perdu en quittant la page (voulu, rien à persister).
 */
export const NB_DOCUMENTS_VISIBLES = 2

export default function DocumentGroupeRepliable<T extends { id: string }>({
  documents,
  renderDocument,
  masqueurAttire,
  visibles = NB_DOCUMENTS_VISIBLES,
}: {
  documents: T[]
  renderDocument: (doc: T) => ReactNode
  /** Vrai pour un document qui mérite d'être signalé même replié (ex. analyse en cours). */
  masqueurAttire?: (doc: T) => boolean
  visibles?: number
}) {
  const [deplie, setDeplie] = useState(false)

  const nbMasques = Math.max(0, documents.length - visibles)
  const affiches = deplie ? documents : documents.slice(0, visibles)
  const attire = !deplie && documents.slice(visibles).some((d) => masqueurAttire?.(d))

  return (
    <>
      {affiches.map((doc) => (
        <Fragment key={doc.id}>{renderDocument(doc)}</Fragment>
      ))}

      {nbMasques > 0 && (
        <button
          type="button"
          onClick={() => setDeplie((v) => !v)}
          aria-expanded={deplie}
          className="self-start rounded-lg px-1 py-1 text-sm font-medium text-indigo-600 transition hover:text-indigo-700"
        >
          {deplie ? "Voir moins" : `Voir les ${nbMasques} autre${nbMasques > 1 ? "s" : ""} document${nbMasques > 1 ? "s" : ""}`}
          {attire && <span className="ml-2 font-normal text-gray-500">· une analyse est en cours</span>}
        </button>
      )}
    </>
  )
}
