/**
 * Service 1.1.17 — « Ce n'est pas une erreur » (garde-fou 4 de la spec).
 * Sans juriste en interne, c'est le seul moyen de corriger un contrôle qui se trompe. L'anomalie
 * reste affichée, marquée : la cacher effacerait le constat.
 */
import { useState } from "react"
import { ApiError } from "../../../shared/api/authApi"
import type { AuditAnomalie } from "../../api/documentAuditApi"

const MOTIF_MAX = 1000

export default function AuditSignalement({
  anomalie,
  onSignaler,
  onAnnuler,
}: {
  anomalie: AuditAnomalie
  onSignaler: (anomalieId: string, motif: string | null) => Promise<void>
  onAnnuler: (anomalieId: string) => Promise<void>
}) {
  const [ouvert, setOuvert] = useState(false)
  const [motif, setMotif] = useState("")
  const [envoi, setEnvoi] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)

  async function annuler() {
    setEnvoi(true)
    setErreur(null)
    try {
      await onAnnuler(anomalie.id)
    } catch (err) {
      setErreur(err instanceof ApiError ? err.message : "Impossible d'annuler le signalement.")
    } finally {
      setEnvoi(false)
    }
  }

  async function envoyer() {
    setEnvoi(true)
    setErreur(null)
    try {
      await onSignaler(anomalie.id, motif.trim() || null)
    } catch (err) {
      setErreur(err instanceof ApiError ? err.message : "Impossible d'envoyer le signalement.")
      setEnvoi(false)
    }
  }

  if (anomalie.statut === "signalee_fausse") {
    return (
      <p className="text-xs text-gray-600">
        <span className="rounded border border-gray-300 px-1.5 py-0.5 text-[11px] font-medium text-gray-700">
          Signalée comme n'étant pas une erreur
        </span>
        {anomalie.signalee_fausse_motif && (
          <span className="ml-2 italic">« {anomalie.signalee_fausse_motif} »</span>
        )}
        <button
          type="button"
          onClick={annuler}
          disabled={envoi}
          className="ml-2 underline underline-offset-2 transition hover:text-gray-900 disabled:opacity-50"
        >
          {envoi ? "Annulation…" : "Annuler"}
        </button>
        {erreur && <span className="ml-2 text-red-700">{erreur}</span>}
      </p>
    )
  }

  if (!ouvert) {
    return (
      <button
        type="button"
        onClick={() => setOuvert(true)}
        className="rounded-lg border border-gray-300 px-2.5 py-1 text-xs text-gray-700 transition hover:bg-gray-50"
      >
        Ce n'est pas une erreur
      </button>
    )
  }

  return (
    <div className="w-full space-y-1.5 rounded-lg border border-gray-200 p-2.5">
      <label className="block text-xs text-gray-700" htmlFor={`motif-${anomalie.id}`}>
        Pourquoi n'est-ce pas une erreur ? (facultatif)
      </label>
      <textarea
        id={`motif-${anomalie.id}`}
        value={motif}
        onChange={(e) => setMotif(e.target.value)}
        maxLength={MOTIF_MAX}
        rows={2}
        className="w-full rounded border border-gray-300 px-2 py-1 text-xs text-gray-800 focus:border-indigo-400 focus:outline-none"
      />
      {erreur && <p className="text-xs text-red-700">{erreur}</p>}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={envoyer}
          disabled={envoi}
          className="rounded-lg border border-indigo-300 px-2.5 py-1 text-xs font-medium text-indigo-700 transition hover:bg-indigo-50 disabled:opacity-50"
        >
          {envoi ? "Envoi…" : "Envoyer"}
        </button>
        <button
          type="button"
          onClick={() => setOuvert(false)}
          disabled={envoi}
          className="text-xs text-gray-600 hover:text-gray-900"
        >
          Annuler
        </button>
      </div>
    </div>
  )
}
