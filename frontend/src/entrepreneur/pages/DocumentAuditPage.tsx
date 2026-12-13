/**
 * Service 1.1.17 — page « Analyse du document » (rapport d'analyse d'un document généré).
 *
 * Route : /entrepreneur/mon-projet/coffre-fort/:documentId/analyse (sous MyProjectLayout).
 * Page et non popup : c'est un rapport qu'on lit et qu'on partage par lien, avec un retour
 * navigateur qui ramène au coffre-fort.
 *
 * ## Les règles de la spec qui gouvernent cet écran
 * 1. Aucun verdict : jamais « conforme », jamais de score.
 * 2. Le périmètre est toujours affiché (« Voir les vérifications effectuées »), même quand tout va
 *    bien : c'est lui qui distingue « rien trouvé » de « n'a pas pu regarder ».
 * 3. `source` et `confiance` toujours visibles (AuditFiabilite).
 * 4. Une anomalie signalée comme fausse reste affichée, marquée.
 *
 * Cette page ne porte que l'état et les appels réseau ; l'affichage vit dans
 * `components/documentAudit/`.
 *
 * L'analyse affichée vit dans l'URL (`?analyse=<id de l'analyse>`) : le rechargement et le lien
 * partagé retrouvent la même analyse. Sans paramètre = la dernière analyse ; choisir la dernière
 * dans le menu retire le paramètre (une seule adresse pour « la dernière »).
 * L'analyse est désignée par SON identifiant, jamais par la version du document : un document peut
 * être analysé plusieurs fois sans changer de version (chaque clic crée une analyse, 1-P.3).
 *
 * Elle ne lance JAMAIS l'analyse d'elle-même : une analyse consomme du quota de modèle, elle part
 * d'un clic.
 *
 * ## Pendant l'analyse
 * L'avancement vient du serveur (`rapport.etapes`), donc il survit à un changement de page : on
 * revient, on relit, on retrouve l'étape en cours. Les résultats déjà trouvés s'affichent tout de
 * suite (provisoires) ; les sections pas encore vérifiées sont montrées « en cours », jamais vides.
 * La relecture est plus lente pendant les appels au modèle, se met en veille onglet masqué, et
 * reprend après une erreur réseau passagère (sinon l'écran resterait figé sans le dire).
 */
import { useEffect, useState } from "react"
import { Link, useNavigate, useOutletContext, useParams, useSearchParams } from "react-router-dom"
import { ApiError } from "../../shared/api/authApi"
import { useAuth } from "../../shared/context/AuthContext"
import {
  cancelAuditAnomalyReport,
  downloadAuditPdf,
  getDocumentAudit,
  getDocumentAuditHistory,
  getDocumentAuditReport,
  launchDocumentAudit,
  reportAuditAnomalyFalse,
  type AuditHistorique,
  type AuditReport,
} from "../api/documentAuditApi"
import AuditLimites from "../components/documentAudit/AuditLimites"
import AuditProgression from "../components/documentAudit/AuditProgression"
import AuditResume from "../components/documentAudit/AuditResume"
import AuditSection from "../components/documentAudit/AuditSection"
import AuditSectionsEnAttente from "../components/documentAudit/AuditSectionsEnAttente"
import { delaiPolling, sectionsEnAttente } from "../components/documentAudit/auditEtapes"
import AuditAnalyseSelect, { formaterDate } from "../components/documentAudit/AuditAnalyseSelect"
import { DOCUMENT_TITRE, REDACTION_ROUTE } from "../components/documentAudit/auditConstantes"
import { grouperParFamille } from "../components/documentAudit/auditGroupes"
import type { MyProjectOutletContext } from "./MyProjectLayout"

const COFFRE_FORT = "/entrepreneur/mon-projet/coffre-fort"

export default function DocumentAuditPage() {
  const { accessToken: jeton } = useAuth()
  // Hors connexion la route ne se monte pas ; la chaîne vide évite un `null` dans tous les appels.
  const accessToken = jeton ?? ""
  const { project } = useOutletContext<MyProjectOutletContext>()
  const { documentId = "" } = useParams<{ documentId: string }>()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const analyseDemandee = searchParams.get("analyse")

  const [rapport, setRapport] = useState<AuditReport | null>(null)
  const [historique, setHistorique] = useState<AuditHistorique[]>([])
  const [chargement, setChargement] = useState(true)
  const [lancement, setLancement] = useState(false)
  const [exportEnCours, setExport] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)
  // Incrémenté après une relecture ratée : relance la boucle de relecture (voir plus bas).
  const [relance, setRelance] = useState(0)

  /** L'analyse demandée, ou la dernière sans paramètre. */
  function lireRapport(analyse: string | null) {
    return analyse
      ? getDocumentAuditReport(accessToken, project.id, documentId, analyse)
      : getDocumentAudit(accessToken, project.id, documentId)
  }

  async function recharger(analyse: string | null) {
    setErreur(null)
    const [demande, liste] = await Promise.all([
      lireRapport(analyse),
      getDocumentAuditHistory(accessToken, project.id, documentId),
    ])
    setHistorique(liste)
    if (analyse && !demande) {
      // Analyse inconnue (lien périmé ou modifié) : on le dit, puis on montre la dernière
      // plutôt qu'un « pas encore analysé » qui serait faux.
      setErreur("Cette analyse est introuvable : voici la dernière analyse de ce document.")
      setRapport(await getDocumentAudit(accessToken, project.id, documentId))
      return
    }
    setRapport(demande)
  }

  useEffect(() => {
    if (!accessToken || !documentId) return
    recharger(analyseDemandee)
      .catch((err) => setErreur(err instanceof ApiError ? err.message : "Impossible de charger l'analyse."))
      .finally(() => setChargement(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- recharger est recréée à chaque rendu
  }, [accessToken, project.id, documentId, analyseDemandee])

  // Le job tourne en fond : tant que le rapport est `en_cours`, on relit.
  // - délai plus long pendant les appels au modèle (`delaiPolling`) ;
  // - onglet masqué : on attend son retour au lieu d'interroger le serveur pour rien ;
  // - relecture ratée (réseau) : `relance` relance la boucle, sinon l'écran resterait figé.
  useEffect(() => {
    if (!accessToken || rapport?.statut !== "en_cours") return
    let minuteur: number | undefined
    const relire = () =>
      lireRapport(analyseDemandee)
        .then((suivant) => (suivant ? setRapport(suivant) : setRelance((n) => n + 1)))
        .catch(() => setRelance((n) => n + 1))
    const auRetour = () => {
      if (!document.hidden) relire()
    }
    if (document.hidden) document.addEventListener("visibilitychange", auRetour, { once: true })
    else minuteur = window.setTimeout(relire, delaiPolling(rapport.etapes))
    return () => {
      window.clearTimeout(minuteur)
      document.removeEventListener("visibilitychange", auRetour)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- lireRapport est recréée à chaque rendu
  }, [accessToken, project.id, documentId, analyseDemandee, rapport, relance])

  async function handleLancer() {
    setLancement(true)
    setErreur(null)
    try {
      await launchDocumentAudit(accessToken, project.id, documentId)
      // La nouvelle analyse est la DERNIÈRE : on quitte une analyse plus ancienne consultée.
      // Le changement d'adresse recharge la page ; sinon on recharge ici (l'écran montre ce que
      // la base contient, on ne fabrique pas le rapport).
      if (analyseDemandee) setSearchParams({})
      else await recharger(null)
    } catch (err) {
      setErreur(err instanceof ApiError ? err.message : "Impossible de lancer l'analyse.")
    } finally {
      setLancement(false)
    }
  }

  const analyseCourante = historique[0]?.id ?? ""

  /** Choisir une analyse = changer l'adresse (le bouton retour du navigateur revient à la précédente).
   *  La dernière analyse n'a pas de paramètre : une seule adresse pour la désigner. */
  function handleChoisirAnalyse(analyseId: string) {
    setSearchParams(analyseId === analyseCourante ? {} : { analyse: analyseId })
  }

  /** Export PDF de l'analyse AFFICHÉE. Un lien direct ne porterait pas le token : on télécharge le
   *  Blob puis on déclenche un `<a>` temporaire. */
  async function handleExporterPdf() {
    if (!rapport) return
    setExport(true)
    setErreur(null)
    try {
      const { blob, filename } = await downloadAuditPdf(accessToken, project.id, documentId, rapport.id)
      const url = URL.createObjectURL(blob)
      const lien = document.createElement("a")
      lien.href = url
      lien.download = filename
      lien.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setErreur(err instanceof ApiError ? err.message : "Impossible de télécharger le PDF.")
    } finally {
      setExport(false)
    }
  }

  /** Le serveur renvoie l'anomalie à jour : on remplace la ligne sans recharger (un rechargement
   *  relancerait le polling et ferait sauter le scroll). */
  function remplacerAnomalie(maj: AuditReport["anomalies"][number]) {
    setRapport((courant) =>
      courant ? { ...courant, anomalies: courant.anomalies.map((a) => (a.id === maj.id ? maj : a)) } : courant,
    )
  }

  async function handleSignaler(anomalieId: string, motif: string | null) {
    remplacerAnomalie(await reportAuditAnomalyFalse(accessToken, project.id, documentId, anomalieId, motif))
  }

  async function handleAnnulerSignalement(anomalieId: string) {
    remplacerAnomalie(await cancelAuditAnomalyReport(accessToken, project.id, documentId, anomalieId))
  }

  /** `cible` est un `code_section` : l'écran de rédaction du type de document, section en paramètre. */
  function handleOuvrirCible(cible: string) {
    const route = REDACTION_ROUTE[rapport?.document_type ?? ""]
    if (route) navigate(`${route}?section=${encodeURIComponent(cible)}`)
  }

  const sections = rapport ? grouperParFamille(rapport.anomalies) : []
  const nbLimites = rapport?.perimetre.filter((e) => !!e.limite).length ?? 0
  const routeRedaction = rapport ? REDACTION_ROUTE[rapport.document_type] : undefined
  const consulteAncienne = !!rapport && !!analyseCourante && rapport.id !== analyseCourante
  const enCours = lancement || rapport?.statut === "en_cours"

  const actions = {
    // Un type sans écran de rédaction n'a pas de bouton : voir `routeRedaction`.
    onOuvrir: routeRedaction ? handleOuvrirCible : () => undefined,
    onSignaler: handleSignaler,
    onAnnuler: handleAnnulerSignalement,
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Link to={COFFRE_FORT} className="text-sm font-medium text-indigo-700 underline-offset-2 hover:underline">
          ← Retour au coffre-fort
        </Link>
      </div>

      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-gray-200 pb-5">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">
            {rapport ? (DOCUMENT_TITRE[rapport.document_type] ?? "Analyse du document") : "Analyse du document"}
          </h1>
          {rapport?.document_nom && (
            <p className="mt-1 break-words text-sm font-medium text-gray-800">Document : {rapport.document_nom}</p>
          )}
          {rapport && (
            <p className="mt-1 text-sm text-gray-600">
              {rapport.statut === "en_cours" ? "Lancée le" : "Analysé le"} {formaterDate(rapport.analyse_le)}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {rapport && (
            <AuditAnalyseSelect
              entrees={historique}
              analyseAffichee={rapport.id}
              onChoisir={handleChoisirAnalyse}
            />
          )}
          {rapport && (
            <button
              type="button"
              onClick={handleExporterPdf}
              disabled={exportEnCours || rapport.statut === "en_cours"}
              title={rapport.statut === "en_cours" ? "Disponible quand l'analyse est terminée" : undefined}
              className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-800 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {exportEnCours ? "Préparation…" : "Télécharger en PDF"}
            </button>
          )}
          <button
            type="button"
            onClick={handleLancer}
            disabled={enCours}
            className="rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {enCours ? "Analyse en cours…" : rapport ? "Relancer l'analyse" : "Lancer l'analyse"}
          </button>
        </div>
      </header>

      {chargement && <p className="text-sm text-gray-600">Chargement…</p>}
      {erreur && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {erreur}
        </p>
      )}

      {!chargement && !rapport && !erreur && (
        <div className="rounded-xl border border-gray-200 p-5">
          <p className="text-sm leading-relaxed text-gray-800">
            Ce document n'a pas encore été analysé. Lancez l'analyse pour voir ce qui a été vérifié et ce qui ne l'a
            pas été.
          </p>
        </div>
      )}

      {rapport?.statut === "en_cours" && (
        <>
          <AuditProgression rapport={rapport} />

          {/* Résultats déjà trouvés : provisoires, et jamais un « rien à signaler » tant que des
              vérifications tournent encore. */}
          <section aria-labelledby="audit-provisoire" className="flex flex-col gap-4">
            <div>
              <h2 id="audit-provisoire" className="text-lg font-semibold text-gray-900">
                {rapport.anomalies.length === 0
                  ? "Aucun point relevé pour l'instant"
                  : `Déjà trouvé : ${rapport.anomalies.length} point${rapport.anomalies.length > 1 ? "s" : ""} à vérifier`}
              </h2>
              <p className="mt-1 text-sm text-gray-600">
                Résultat provisoire. D'autres points peuvent s'ajouter quand l'analyse sera terminée.
              </p>
            </div>
            {sections.map((s) => (
              <AuditSection key={s.famille} section={s} actions={actions} />
            ))}
            <AuditSectionsEnAttente etapes={sectionsEnAttente(rapport.etapes)} />
          </section>
        </>
      )}

      {rapport?.statut === "echec" && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3">
          <p className="text-sm font-semibold text-amber-900">L'analyse n'a pas pu être réalisée.</p>
          <p className="mt-0.5 text-sm text-amber-900">
            {rapport.message_statut ??
              "Les vérifications n'ont pas eu lieu : ce document n'est pas analysé, il n'est pas conforme."}
          </p>
        </div>
      )}

      {rapport && rapport.statut !== "en_cours" && (
        <>
          {/* Une analyse qui n'est plus la dernière : sans ce rappel, l'utilisateur pourrait corriger
              sur la base d'une analyse périmée. */}
          {consulteAncienne && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3">
              <p className="text-sm text-amber-900">Vous consultez une analyse plus ancienne de ce document.</p>
              <button
                type="button"
                onClick={() => handleChoisirAnalyse(analyseCourante)}
                className="text-sm font-semibold text-amber-900 underline underline-offset-2"
              >
                Revenir à la dernière analyse
              </button>
            </div>
          )}

          <AuditResume rapport={rapport} sections={sections} nbLimites={nbLimites} />

          {sections.map((s) => (
            <AuditSection key={s.famille} section={s} actions={actions} />
          ))}

          <AuditLimites perimetre={rapport.perimetre} messageStatut={rapport.message_statut} />

          {!routeRedaction && sections.length > 0 && (
            <p className="text-sm text-gray-600">
              Ce type de document n'a pas d'écran de rédaction à ouvrir depuis l'analyse : les constats sont listés
              sans lien.
            </p>
          )}

          <p className="border-t border-gray-200 pt-4 text-xs leading-relaxed text-gray-600">
            Analyse automatique : elle ne remplace pas un conseil juridique. Rien n'est modifié dans votre document.
          </p>
        </>
      )}
    </div>
  )
}
