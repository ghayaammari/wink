/**
 * `DocumentAuditPanel` — le rapport d'analyse d'un document généré.
 *
 * ## Les trois règles qui gouvernent cet écran
 *
 * **1. Aucun verdict.** Ni score, ni « conforme », ni « 2 problems à corriger
 * sur 5 ». Le panneau affiche des COMPTEES (`3 bloquants, 1 important`) et des
 * anomalies nommées. Un verdict est une conclusion que l'utilisateur ne peut pas
 * vérifier : il la lira, conclura que tout va bien, et cessera de chercher.
 *
 * **2. Le périmètre est affiché même quand tout va bien.** C'est ce qui distingue
 * « 7 contrôles ont tourné, rien trouvé » de « 2 contrôles n'ont pas pu
 * tourner ». Un écran qui n'affiche le périmètre qu'en cas d'anomalie ne peut
 * pas transmettre cette différence — et cette différence est tout l'intérêt de
 * l'outil.
 *
 * **3. Les anomalies sont groupées par cible, pas seulement par gravité.**
 * Mesuré sur un vrai document : 14 placeholders différents sont signalés sur la
 * MÊME page. Listés à plat, l'utilisateur voit 14 lignes « En-tête des
 * statuts » sans comprendre que c'est un seul endroit à regarder. Groupés, il
 * voit « En-tête des statuts — 11 champs manquants » et il sait où aller.
 */
import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { ApiError } from "../../shared/api/authApi"
import {
  getDocumentAudit,
  getDocumentAuditHistory,
  getDocumentAuditVersion,
  launchDocumentAudit,
  type AuditAnomalie,
  type AuditGravite,
  type AuditHistorique,
  type AuditPerimetreEntry,
  type AuditReport,
} from "../api/documentAuditApi"

/**
 * Où mène un « Voir ».
 *
 * `cible` EST un `code_section` du gabarit : la page de rédaction des statuts
 * s'en sert déjà pour rouvrir la section à corriger quand une alerte de garde-fou
 * se déclenche (StatutsSasPage.tsx, `handleCorriger`). Le lien renvoie donc
 * exactement la même chose, en entrée d'écran.
 *
 * Un type de document sans écran de rédaction n'a pas de lien : mieux vaut pas
 * de bouton qu'un bouton qui mène nulle part.
 */
const REDACTION_ROUTE: Record<string, string> = {
  statuts: "/entrepreneur/mon-projet/statuts",
  pacte_fondateurs: "/entrepreneur/mon-projet/pacte-fondateurs-v2",
}

const GRAVITE_STYLE: Record<AuditGravite, string> = {
  bloquant: "bg-red-50 text-red-700 border-red-200",
  important: "bg-amber-50 text-amber-700 border-amber-200",
  mineur: "bg-gray-50 text-gray-600 border-gray-200",
}

const GRAVITE_LABEL: Record<AuditGravite, string> = {
  bloquant: "Bloquant",
  important: "Important",
  mineur: "Mineur",
}

/** Les graves d'abord : c'est l'ordre de lecture d'un humain. */
const ORDRE_GRAVITE: AuditGravite[] = ["bloquant", "important", "mineur"]

interface GroupeCible {
  cle: string
  libelle: string
  est_ouvrable: boolean
  cible: string | null
  cible_type: string
  anomalies: AuditAnomalie[]
}

function grouperParCible(anomalies: AuditAnomalie[]): GroupeCible[] {
  const groupes = new Map<string, GroupeCible>()
  for (const anomalie of anomalies) {
    const cle = anomalie.cible ?? "(sans cible)"
    let groupe = groupes.get(cle)
    if (!groupe) {
      groupe = {
        cle,
        libelle: anomalie.cible_libelle ?? cle,
        // Une anomalie ouvrable suffit à rendre le groupe ouvrable.
        est_ouvrable: false,
        cible: anomalie.cible,
        cible_type: anomalie.cible_type,
        anomalies: [],
      }
      groupes.set(cle, groupe)
    }
    groupe.anomalies.push(anomalie)
    groupe.est_ouvrable = groupe.est_ouvrable || anomalie.est_ouvrable
  }
  return [...groupes.values()].sort((a, b) => {
    const pire = (g: GroupeCible) =>
      Math.min(...g.anomalies.map((a) => ORDRE_GRAVITE.indexOf(a.gravite)))
    return pire(a) - pire(b) || a.libelle.localeCompare(b.libelle, "fr")
  })
}

function Compteurs({ rapport }: { rapport: AuditReport }) {
  const c = rapport.compteurs ?? {}
  return (
    <div className="flex flex-wrap gap-2">
      {ORDRE_GRAVITE.map((g) => {
        const n = c[g] ?? 0
        if (n === 0) return null
        return (
          <span
            key={g}
            className={`rounded-full border px-2.5 py-1 text-xs font-medium ${GRAVITE_STYLE[g]}`}
          >
            {n} {GRAVITE_LABEL[g].toLowerCase()}
            {n > 1 ? "s" : ""}
          </span>
        )
      })}
      <span className="rounded-full border border-gray-200 bg-white px-2.5 py-1 text-xs text-gray-500">
        analysé le {new Date(rapport.analyse_le).toLocaleString("fr-FR")}
        {rapport.duree_ms != null && ` en ${rapport.duree_ms} ms`}
      </span>
    </div>
  )
}

/** Le périmètre, toujours. C'est lui qui empêche le faux silence. */
function Perimetre({ entrees }: { entrees: AuditPerimetreEntry[] }) {
  if (entrees.length === 0) return null
  return (
    <details className="rounded-lg border border-gray-200 bg-gray-50/60">
      <summary className="cursor-pointer px-3 py-2 text-xs font-medium text-gray-700">
        Ce qui a été vérifié ({entrees.length} contrôle{entrees.length > 1 ? "s" : ""})
      </summary>
      <ul className="space-y-2 px-3 pb-3">
        {entrees.map((entree) => (
          <li key={entree.code_controle} className="text-xs">
            <div className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-mono text-[11px] text-gray-400">{entree.code_controle}</span>
              <span className="font-medium text-gray-800">{entree.libelle}</span>
              <span
                className={
                  entree.statut === "non_effectue"
                    ? "text-amber-700"
                    : entree.statut === "avec_anomalies"
                      ? "text-red-700"
                      : "text-gray-500"
                }
              >
                {entree.statut === "non_effectue"
                  ? "non effectué"
                  : entree.statut === "avec_anomalies"
                    ? `${entree.nb_anomalies} anomalie${entree.nb_anomalies > 1 ? "s" : ""}`
                    : "aucune anomalie"}
              </span>
            </div>
            {entree.detail && (
              <p className="mt-0.5 pl-1 text-gray-600">{entree.detail}</p>
            )}
          </li>
        ))}
      </ul>
    </details>
  )
}

function Groupe({
  groupe,
  onOuvrir,
}: {
  groupe: GroupeCible
  onOuvrir: (cible: string, cibleType: string) => void
}) {
  return (
    <div className="rounded-lg border border-gray-200">
      <div className="flex items-center justify-between gap-2 border-b border-gray-100 bg-gray-50/60 px-3 py-2">
        <span className="truncate text-sm font-medium text-gray-800">{groupe.libelle}</span>
        <div className="flex shrink-0 items-center gap-2">
          <span className="text-xs text-gray-500">
            {groupe.anomalies.length} anomalie{groupe.anomalies.length > 1 ? "s" : ""}
          </span>
          {groupe.est_ouvrable && groupe.cible && (
            <button
              type="button"
              onClick={() => onOuvrir(groupe.cible as string, groupe.cible_type)}
              className="rounded border border-indigo-200 px-2 py-0.5 text-xs font-medium text-indigo-600 transition hover:bg-indigo-50"
            >
              Voir
              {groupe.anomalies.length > 1 ? ` les ${groupe.anomalies.length}` : ""}
            </button>
          )}
        </div>
      </div>
      <ul className="divide-y divide-gray-100">
        {groupe.anomalies.map((anomalie) => (
          <li key={anomalie.id} className="px-3 py-2">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${GRAVITE_STYLE[anomalie.gravite]}`}
              >
                {GRAVITE_LABEL[anomalie.gravite]}
              </span>
              <span className="text-sm font-medium text-gray-900">
                {anomalie.message_court}
              </span>
              <span className="font-mono text-[10px] text-gray-400">
                {anomalie.code_controle}
              </span>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-gray-600">{anomalie.message}</p>
            {anomalie.incertitude && (
              <p className="mt-1 text-xs italic text-gray-500">
                {anomalie.incertitude}
              </p>
            )}
            {anomalie.notes && anomalie.notes.length > 0 && (
              <ul className="mt-1 list-inside list-disc text-xs text-gray-500">
                {anomalie.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** L'historique : un rapport par version de document. */
function Historique({
  entrees,
  versionCourante,
  versionAffichee,
  onChoisir,
}: {
  entrees: AuditHistorique[]
  versionCourante: string
  versionAffichee: string
  onChoisir: (versionId: string) => void
}) {
  if (entrees.length <= 1) return null
  return (
    <details className="rounded-lg border border-gray-200">
      <summary className="cursor-pointer px-3 py-2 text-xs font-medium text-gray-700">
        Analyses précédentes ({entrees.length})
      </summary>
      <ul className="divide-y divide-gray-100">
        {entrees.map((entree) => {
          const c = entree.compteurs ?? {}
          const estAffichee = entree.document_version_id === versionAffichee
          return (
            <li key={entree.id} className="flex items-center justify-between gap-2 px-3 py-2">
              <button
                type="button"
                onClick={() => onChoisir(entree.document_version_id)}
                className={`text-left text-xs ${
                  estAffichee ? "font-medium text-indigo-700" : "text-gray-700 hover:text-indigo-600"
                }`}
              >
                {new Date(entree.analyse_le).toLocaleString("fr-FR")}
                {entree.document_version_id === versionCourante && (
                  <span className="ml-1 text-[10px] text-gray-400">(version actuelle)</span>
                )}
                {estAffichee && <span className="ml-1 text-[10px]">— affichée</span>}
              </button>
              <span className="shrink-0 text-xs text-gray-500">
                {c.bloquant ?? 0} bloq · {c.important ?? 0} imp
              </span>
            </li>
          )
        })}
      </ul>
    </details>
  )
}

export default function DocumentAuditPanel({
  accessToken,
  projectId,
  documentId,
  onClose,
}: {
  accessToken: string
  projectId: string
  documentId: string
  onClose: () => void
}) {
  const navigate = useNavigate()
  const [rapport, setRapport] = useState<AuditReport | null>(null)
  const [historique, setHistorique] = useState<AuditHistorique[]>([])
  const [chargement, setChargement] = useState(true)
  const [lancement, setLancement] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)

  async function recharger() {
    const [courant, liste] = await Promise.all([
      getDocumentAudit(accessToken, projectId, documentId),
      getDocumentAuditHistory(accessToken, projectId, documentId),
    ])
    setRapport(courant)
    setHistorique(liste)
  }

  useEffect(() => {
    if (!accessToken) return
    // Pas de `setChargement(true)` ici : le coffre-fort ne monte le panneau que
    // pour un document, et referme (`auditDoc = null`) avant d'en ouvrir un
    // autre — donc le composant est toujours neuf ici, et ses états sont déjà à
    // leur valeur initiale. Remettre `chargement` à true ici déclencherait un
    // rendu de plus sans rien gagner.
    recharger()
      .catch((err) =>
        setErreur(
          err instanceof ApiError ? err.message : "Impossible de charger l'analyse.",
        ),
      )
      .finally(() => setChargement(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- recharger est recreated a chaque rendu
  }, [accessToken, projectId, documentId])

  // Le job tourne en fond : tant que le rapport est `en_cours`, on relit.
  useEffect(() => {
    if (!accessToken || rapport?.statut !== "en_cours") return
    const minuteur = window.setTimeout(() => {
      getDocumentAudit(accessToken, projectId, documentId)
        .then((suivant) => {
          if (suivant) setRapport(suivant)
        })
        .catch(() => undefined)
    }, 1500)
    return () => window.clearTimeout(minuteur)
  }, [accessToken, projectId, documentId, rapport])

  async function handleLancer() {
    if (!accessToken) return
    setLancement(true)
    setErreur(null)
    try {
      await launchDocumentAudit(accessToken, projectId, documentId)
      // Le rapport vient d'être remplacé par une ligne `en_cours` : on recharge
      // plutôt que de le fabriquer ici, pour que l'écran montre exactement ce
      // que la base contient.
      await recharger()
    } catch (err) {
      setErreur(
        err instanceof ApiError ? err.message : "Impossible de lancer l'analyse.",
      )
    } finally {
      setLancement(false)
    }
  }

  /** Consultation d'un rapport d'une version précédente. */
  async function handleVoirVersion(versionId: string) {
    if (!accessToken) return
    setErreur(null)
    try {
      const ancien = await getDocumentAuditVersion(accessToken, projectId, documentId, versionId)
      if (ancien) setRapport(ancien)
    } catch (err) {
      setErreur(err instanceof ApiError ? err.message : "Impossible de charger cette analyse.")
    }
  }

  /** Retour à la version courante — indispensable après avoir consulté un
   *  rapport plus ancien, sinon l'écran reste sur une analyse qui n'est plus le
   *  dernier état du document. */
  function handleRevenirCourant() {
    if (!accessToken || !rapport) return
    if (rapport.document_version_id === historique[0]?.document_version_id) return
    getDocumentAudit(accessToken, projectId, documentId)
      .then((courant) => {
        if (courant) setRapport(courant)
      })
      .catch(() => undefined)
  }

  /** Le « Voir » : `cible` est un `code_section`, donc la cible est l'écran de
   *  rédaction du type de document, avec la section en paramètre. */
  function handleOuvrirCible(cible: string) {
    const route = REDACTION_ROUTE[rapport?.document_type ?? ""]
    if (!route) return
    navigate(`${route}?section=${encodeURIComponent(cible)}`)
    onClose()
  }

  const groupes = rapport ? grouperParCible(rapport.anomalies) : []
  const routeRedaction = rapport ? REDACTION_ROUTE[rapport.document_type] : undefined

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4">
      <div className="w-full max-w-3xl rounded-xl bg-white shadow-xl">
        <div className="flex items-start justify-between gap-3 border-b border-gray-100 p-4">
          <div>
            <h2 className="text-base font-semibold text-gray-900">Analyse du document</h2>
            <p className="mt-0.5 text-xs text-gray-500">
              {rapport ? (
                <>
                  {rapport.perimetre.length} contrôle{rapport.perimetre.length > 1 ? "s" : ""}{" "}
                  effectué{rapport.perimetre.length > 1 ? "s" : ""} ·{" "}
                  {rapport.anomalies.length} anomalie{rapport.anomalies.length > 1 ? "s" : ""}
                </>
              ) : (
                "Aucune analyse pour cette version du document."
              )}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={handleLancer}
              disabled={lancement || rapport?.statut === "en_cours"}
              className="rounded-lg border border-indigo-200 px-3 py-1.5 text-xs font-medium text-indigo-600 transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {lancement || rapport?.statut === "en_cours" ? "Analyse en cours…" : "Analyser"}
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Fermer"
              className="flex h-7 w-7 items-center justify-center rounded-lg text-gray-400 transition hover:bg-gray-100 hover:text-gray-600"
            >
              ✕
            </button>
          </div>
        </div>

        <div className="max-h-[70vh] space-y-4 overflow-y-auto p-4">
          {chargement && <p className="text-sm text-gray-400">Chargement…</p>}
          {erreur && <p className="text-sm text-red-600">{erreur}</p>}

          {rapport?.statut === "en_cours" && (
            <p className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm text-indigo-700">
              L'analyse est en cours. Ce document n'est pas encore analysé.
            </p>
          )}

          {rapport?.statut === "echec" && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2">
              <p className="text-sm font-medium text-amber-800">
                L'analyse n'a pas pu être réalisée.
              </p>
              <p className="mt-0.5 text-xs text-amber-700">
                {rapport.message_statut ??
                  "Les vérifications n'ont pas eu lieu : ce document n'est pas analysé, il n'est pas conforme."}
              </p>
            </div>
          )}

          {rapport && rapport.statut !== "en_cours" && (
            <>
              {/* L'utilisateur consulte un rapport qui n'est plus le dernier
                  état du document : il faut le lien de retour, sinon il pourrait
                  corriger sur la base d'une analyse périmée. */}
              {historique.length > 1 &&
                rapport.document_version_id !== historique[0]?.document_version_id && (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2">
                    <p className="text-xs text-amber-800">
                      Vous consultez l'analyse d'une version précédente du document.
                    </p>
                    <button
                      type="button"
                      onClick={handleRevenirCourant}
                      className="shrink-0 rounded border border-amber-300 px-2 py-0.5 text-xs font-medium text-amber-800 transition hover:bg-amber-100"
                    >
                      Revenir à la version actuelle
                    </button>
                  </div>
                )}

              <Historique
                entrees={historique}
                versionCourante={historique[0]?.document_version_id ?? ""}
                versionAffichee={rapport.document_version_id}
                onChoisir={handleVoirVersion}
              />

              {/* Le disclaimer ne couvre pas le faux silence : ce qui suit
                  n'est pas une mise en garde, c'est l'information sur ce que
                  le rapport couvre réellement. */}
              <div className="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2">
                <p className="text-xs leading-relaxed text-gray-600">
                  {rapport.perimetre.length} vérification
                  {rapport.perimetre.length > 1 ? "s" : ""} automatisée
                  {rapport.perimetre.length > 1 ? "s" : ""} sur ce document. Une
                  vérification automatique ne remplace pas un conseil juridique.
                </p>
              </div>

              {rapport.message_statut && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2">
                  <p className="text-xs font-medium text-amber-800">
                    Ce que ce rapport ne couvre pas
                  </p>
                  <p className="mt-0.5 text-xs leading-relaxed text-amber-700">
                    {rapport.message_statut}
                  </p>
                </div>
              )}

              <Compteurs rapport={rapport} />

              {rapport.anomalies.length === 0 ? (
                <div className="rounded-lg border border-gray-200 px-3 py-3">
                  <p className="text-sm text-gray-700">
                    Aucune anomalie signalée.
                  </p>
                  <p className="mt-1 text-xs text-gray-500">
                    Cela ne veut pas dire que le document est conforme :{" "}
                    {rapport.controles_non_effectues.length > 0
                      ? `${rapport.controles_non_effectues.length} vérification(s) n'ont pas pu être faites.`
                      : "seulement que les vérifications ci-dessous n'ont rien trouvé."}
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  {groupes.map((groupe) => (
                    <Groupe
                      key={groupe.cle}
                      groupe={groupe}
                      onOuvrir={handleOuvrirCible}
                    />
                  ))}
                </div>
              )}

              <Perimetre entrees={rapport.perimetre} />

              {/* Un type de document sans écran de rédaction n'a pas de bouton
                  « Voir » : mieux vaut pas de lien qu'un lien qui mène nulle
                  part. */}
              {!routeRedaction && groupes.length > 0 && (
                <p className="text-xs text-gray-500">
                  Ce type de document n'a pas d'écran de rédaction à ouvrir depuis
                  l'analyse : les constats sont listés ci-dessus sans cible
                  cliquable.
                </p>
              )}
            </>
          )}

          {!chargement && !rapport && !erreur && (
            <p className="text-sm text-gray-500">
              Ce document n'a pas encore été analysé. Lancez l'analyse pour voir
              ce qui a été vérifié et ce qui ne l'a pas été.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
