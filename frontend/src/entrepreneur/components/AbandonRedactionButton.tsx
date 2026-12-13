/**
 * `AbandonRedactionButton` — « Annuler la rédaction ».
 *
 * ## Le blocage qu'il supprime
 *
 * `document_generation_sessions` a une contrainte d'unicité sur
 * `(project_id, document_type)` : il n'y a qu'une seule session de rédaction par
 * type de document et par projet. Une fois qu'on a commencé à répondre, on reste
 * dedans.
 *
 * Le bouton « Recréer de nouveaux statuts » qui existait ne réparait pas ça,
 * pour deux raisons :
 *
 * 1. il n'apparaissait que sous `currentSection.document_deja_genere` — donc
 *    **uniquement après avoir généré un document**. Un utilisateur à mi-parcours,
 *    qui veut juste abandonner, n'avait **aucune sortie** ;
 * 2. il appelait `restart`, qui vide les réponses mais **conserve la ligne de
 *    session** : même `id`, même `created_at`, même conversation de copilot
 *    rattachée. Deux rédactions successives indiscernables.
 *
 * Ce bouton appelle `abandon`, qui **supprime** la session.
 *
 * ## Ce qui est perdu, et ce qui ne l'est pas
 *
 * La confirmation le dit explicitement, parce que la distinction n'est pas
 * évidente pour l'utilisateur :
 *
 * | Perdu | Conservé |
 * |---|---|
 * | Les réponses du questionnaire en cours | Les documents déjà générés, dans le coffre-fort |
 * | L'avancement dans le parcours | L'historique des analyses de ces documents |
 *
 * Abandonner une rédaction n'annule pas un acte déjà accompli. Le document
 * généré reste dans le coffre-fort, avec son rapport d'analyse.
 *
 * ## Pourquoi une confirmation, et pas un clic direct
 *
 * Le geste est destructif et non réversible : il n'y a pas de « annuler
 * l'annulation ». Un `window.confirm` — qui est le précédent dans ce dépôt
 * (`TeamCapitalPage.tsx`) — suffirait, mais il ne permet pas d'écrire *ce qui est
 * perdu*. Or c'est précisément l'information qui permet à l'utilisateur de
 * décider. Un `Modal` partagé existe déjà : on s'en sert.
 */
import { useState } from "react"
import { ApiError } from "../../shared/api/authApi"
import Modal from "../../shared/components/Modal"
import {
  abandonDocumentGeneration,
  type DocumentGenerationDocumentType,
  type SectionStateRead,
} from "../api/documentGenerationApi"

interface Props {
  accessToken: string | null
  projectId: string
  documentType: DocumentGenerationDocumentType
  /** `document_deja_genere` : un document existe, l'annulation ne le touche pas. */
  documentDejaGenere: boolean
  /** Nombre de réponses déjà saisies — affiché pour que l'enjeu soit concret. */
  nbReponses: number
  /** Appliqué après l'annulation : souvent remettre le parcours à zéro. */
  onAnnule: (section: SectionStateRead | null) => void
  className?: string
}

export default function AbandonRedactionButton({
  accessToken,
  projectId,
  documentType,
  documentDejaGenere,
  nbReponses,
  onAnnule,
  className,
}: Props) {
  const [confirmOuvert, setConfirmOuvert] = useState(false)
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)

  // Rien à annuler tant qu'aucune réponse n'a été donnée : le bouton n'aurait
  // rien a faire et son existence ici l'utilisateur.
  if (nbReponses === 0) return null

  async function handleConfirmer() {
    if (!accessToken) return
    setEnCours(true)
    setErreur(null)
    try {
      const section = await abandonDocumentGeneration(accessToken, projectId, documentType)
      setConfirmOuvert(false)
      onAnnule(section)
    } catch (err) {
      setErreur(
        err instanceof ApiError ? err.message : "Impossible d'annuler la rédaction.",
      )
    } finally {
      setEnCours(false)
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setConfirmOuvert(true)}
        className={
          className ??
          "self-start text-xs font-medium text-gray-400 underline underline-offset-2 transition hover:text-red-600"
        }
      >
        Annuler la rédaction
      </button>

      {confirmOuvert && (
        <Modal title="Annuler la rédaction ?" onClose={() => setConfirmOuvert(false)}>
          <div className="space-y-4">
            <p className="text-sm text-gray-700">
              {nbReponses} réponse
              {nbReponses > 1 ? "s" : ""} déjà saisie{nbReponses > 1 ? "s" : ""} seront
              supprimées, et la rédaction repartira de zéro.
            </p>

            {documentDejaGenere && (
              <p className="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-xs text-gray-600">
                Le document que vous avez déjà généré{" "}
                <strong className="font-medium text-gray-800">restera dans votre coffre-fort</strong>, avec
                son analyse. Annuler la rédaction ne le supprime pas.
              </p>
            )}

            <p className="text-xs text-gray-500">
              Cette action est définitive : les réponses supprimées ne pourront pas être
              retrouvées.
            </p>

            {erreur && <p className="text-sm text-red-600">{erreur}</p>}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmOuvert(false)}
                disabled={enCours}
                className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-700 transition hover:bg-gray-50 disabled:opacity-50"
              >
                Continuer la rédaction
              </button>
              <button
                type="button"
                onClick={handleConfirmer}
                disabled={enCours}
                className="rounded-lg bg-red-600 px-3 py-1.5 text-sm font-medium text-white transition hover:bg-red-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {enCours ? "Annulation…" : "Oui, annuler"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}
