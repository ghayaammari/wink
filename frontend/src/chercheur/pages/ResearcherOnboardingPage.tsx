import { FileText, FlaskConical, GraduationCap } from "lucide-react"
import { type FormEvent, useState } from "react"
import { useNavigate } from "react-router-dom"
import { ApiError } from "../../shared/api/authApi"
import OnboardingShell from "../../shared/components/onboarding/OnboardingShell"
import { ONBOARDING_CHOICE_CLASS, ONBOARDING_INPUT_CLASS } from "../../shared/components/onboarding/onboardingStyles"
import StepActions from "../../shared/components/onboarding/StepActions"
import type { StepItem } from "../../shared/components/onboarding/StepList"
import { useAuth } from "../../shared/context/AuthContext"
import ResearchDomainsInput from "../components/ResearchDomainsInput"
import { completeOnboarding, type ExtractionPreference } from "../api/researcherProfileApi"

const EXTRACTION_OPTIONS: { value: ExtractionPreference; label: string }[] = [
  { value: "extraire", label: "Extraire automatiquement depuis HAL / OpenAlex" },
  { value: "deposer", label: "Déposer mes travaux manuellement" },
  { value: "les_deux", label: "Les deux" },
]

const STEPS: StepItem[] = [
  { id: "affiliation", label: "Votre établissement", description: "Dites-nous où vous menez vos recherches.", icon: GraduationCap },
  {
    id: "domains",
    label: "Vos domaines de recherche",
    description: "Ajoutez les domaines qui décrivent votre expertise. Vous pouvez passer.",
    icon: FlaskConical,
  },
  { id: "works", label: "Vos travaux", description: "Choisissez comment Wink récupère vos publications.", icon: FileText },
]

/**
 * Onboarding chercheur en 3 étapes (établissement, domaines, travaux/ORCID),
 * envoyées en un seul appel à la fin (POST /chercheur/onboarding — décision
 * actée : pas de sauvegarde intermédiaire, l'onboarding est court). Les
 * réponses vivent donc dans l'état local : un rechargement de page les efface.
 *
 * Pas de sidebar de dashboard ici volontairement — le profil n'est pas encore
 * complet, pas de dashboard à montrer avant la fin du parcours.
 */
export default function ResearcherOnboardingPage() {
  const { accessToken } = useAuth()
  const navigate = useNavigate()

  const [stepIndex, setStepIndex] = useState(0)
  const [affiliation, setAffiliation] = useState("")
  const [extractionPreference, setExtractionPreference] = useState<ExtractionPreference | null>(null)
  const [orcidId, setOrcidId] = useState("")
  const [domains, setDomains] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const needsOrcid = extractionPreference === "extraire" || extractionPreference === "les_deux"
  const isLastStep = stepIndex === STEPS.length - 1

  function goTo(index: number) {
    setError(null)
    setStepIndex(index)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!isLastStep) {
      goTo(stepIndex + 1)
      return
    }
    if (!accessToken || !extractionPreference) return

    // Même règle que côté backend (MissingOrcidError) — vérifiée aussi ici pour
    // un retour immédiat sans aller-retour réseau inutile.
    if (needsOrcid && !orcidId.trim()) {
      setError("L'identifiant ORCID est requis pour cette option.")
      return
    }

    setError(null)
    setIsSubmitting(true)
    try {
      await completeOnboarding(accessToken, {
        affiliation,
        extraction_preference: extractionPreference,
        orcid_id: needsOrcid ? orcidId : null,
        research_domains: domains,
      })
      navigate("/chercheur")
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <OnboardingShell
      steps={STEPS}
      currentIndex={stepIndex}
      onStepSelect={goTo}
      completion={Math.round((stepIndex / STEPS.length) * 100)}
      progressLabel="Progression"
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        {stepIndex === 0 && (
          <input
            type="text"
            aria-label="Établissement / affiliation"
            placeholder="Établissement / affiliation"
            value={affiliation}
            onChange={(e) => setAffiliation(e.target.value)}
            required
            className={ONBOARDING_INPUT_CLASS}
          />
        )}

        {stepIndex === 1 && <ResearchDomainsInput domains={domains} onChange={setDomains} />}

        {stepIndex === 2 && (
          <>
            <div className="flex flex-col gap-2" role="radiogroup" aria-label="Ajout des travaux">
              {EXTRACTION_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={extractionPreference === option.value}
                  onClick={() => setExtractionPreference(option.value)}
                  className={ONBOARDING_CHOICE_CLASS(extractionPreference === option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>
            {needsOrcid && (
              <input
                type="text"
                aria-label="Identifiant ORCID"
                placeholder="Identifiant ORCID (ex: 0000-0002-1825-0097)"
                value={orcidId}
                onChange={(e) => setOrcidId(e.target.value)}
                required
                className={ONBOARDING_INPUT_CLASS}
              />
            )}
          </>
        )}

        {error && (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        )}

        <StepActions
          onBack={stepIndex > 0 ? () => goTo(stepIndex - 1) : undefined}
          primaryLabel={isLastStep ? "Terminer" : "Continuer"}
          isLoading={isSubmitting}
          disabled={isLastStep && !extractionPreference}
        />
      </form>
    </OnboardingShell>
  )
}
