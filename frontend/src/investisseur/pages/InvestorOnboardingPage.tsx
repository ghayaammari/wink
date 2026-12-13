import { Briefcase, Target } from "lucide-react"
import { type FormEvent, useState } from "react"
import { useNavigate } from "react-router-dom"
import { ApiError } from "../../shared/api/authApi"
import OnboardingShell from "../../shared/components/onboarding/OnboardingShell"
import { ONBOARDING_INPUT_CLASS } from "../../shared/components/onboarding/onboardingStyles"
import StepActions from "../../shared/components/onboarding/StepActions"
import type { StepItem } from "../../shared/components/onboarding/StepList"
import { useAuth } from "../../shared/context/AuthContext"
import { completeOnboarding, type InvestorType } from "../api/investorProfileApi"

const INVESTOR_TYPE_OPTIONS: { value: InvestorType; label: string }[] = [
  { value: "vc", label: "VC (capital-risque)" },
  { value: "business_angel", label: "Business angel" },
  { value: "family_office", label: "Family office" },
  { value: "corporate_vc", label: "Corporate VC" },
  { value: "fonds_public", label: "Fonds public (ex: Bpifrance)" },
  { value: "autre", label: "Autre" },
]

const STEPS: StepItem[] = [
  { id: "identity", label: "Qui êtes-vous ?", description: "Votre type d'investisseur et le nom de votre structure.", icon: Briefcase },
  {
    id: "approach",
    label: "Votre approche",
    description: "Votre thèse d'investissement et un contact pour les startups. Tout reste modifiable plus tard.",
    icon: Target,
  },
]

/** Onboarding investisseur en 2 étapes (identité, approche), un seul appel
 * POST /investisseur/onboarding à la fin. investor_type est obligatoire (voir
 * InvestorOnboardingRequest côté backend). Au moins un des deux champs de la
 * 2e étape (thèse ou email de contact) est aussi requis — validé ici pour un
 * message immédiat sans aller-retour serveur. Les réponses vivent dans l'état
 * local : un rechargement de page les efface. */
export default function InvestorOnboardingPage() {
  const { accessToken } = useAuth()
  const navigate = useNavigate()
  const [stepIndex, setStepIndex] = useState(0)
  const [investorType, setInvestorType] = useState<InvestorType | "">("")
  const [organizationName, setOrganizationName] = useState("")
  const [investmentThesis, setInvestmentThesis] = useState("")
  const [contactEmail, setContactEmail] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const isLastStep = stepIndex === STEPS.length - 1

  function goTo(index: number) {
    setError(null)
    setStepIndex(index)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()

    if (!investorType) {
      setError("Sélectionnez votre type d'investisseur.")
      return
    }
    if (!isLastStep) {
      goTo(stepIndex + 1)
      return
    }
    if (!accessToken) return
    if (!investmentThesis.trim() && !contactEmail.trim()) {
      setError("Renseignez au moins votre thèse d'investissement ou votre email de contact.")
      return
    }

    setError(null)
    setIsSubmitting(true)
    try {
      await completeOnboarding(accessToken, {
        investor_type: investorType,
        organization_name: organizationName.trim() || null,
        investment_thesis: investmentThesis.trim() || null,
        contact_email: contactEmail.trim() || null,
      })
      navigate("/investisseur", { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? formatApiErrorMessage(err.message) : "La complétion du profil a échoué.")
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
          <>
            <select
              aria-label="Type d'investisseur"
              value={investorType}
              onChange={(e) => setInvestorType(e.target.value as InvestorType)}
              className={ONBOARDING_INPUT_CLASS}
            >
              <option value="">Quel type d'investisseur êtes-vous ?</option>
              {INVESTOR_TYPE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <input
              type="text"
              aria-label="Organisation (optionnel)"
              value={organizationName}
              onChange={(e) => setOrganizationName(e.target.value)}
              placeholder="Nom du fonds ou de l'organisation (optionnel)"
              className={ONBOARDING_INPUT_CLASS}
            />
          </>
        )}

        {stepIndex === 1 && (
          <>
            <textarea
              aria-label="Thèse d'investissement"
              value={investmentThesis}
              onChange={(e) => setInvestmentThesis(e.target.value)}
              rows={5}
              placeholder="Quels types de startups recherchez-vous ?"
              className={ONBOARDING_INPUT_CLASS}
            />
            <input
              type="email"
              aria-label="Email de contact"
              value={contactEmail}
              onChange={(e) => setContactEmail(e.target.value)}
              placeholder="Email de contact (ex : contact@fonds.com)"
              className={ONBOARDING_INPUT_CLASS}
            />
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
        />
      </form>
    </OnboardingShell>
  )
}

/** FastAPI renvoie le detail d'une 422 Pydantic comme un tableau d'objets
 * ({loc, msg, type, ...}), pas une simple string — ApiError.message peut
 * donc être ce tableau sérialisé en "[object Object]" si on l'affiche tel
 * quel. On en extrait un message lisible dans ce cas, sinon on garde la
 * string telle quelle (cas des erreurs métier volontaires, ex:
 * "investment_thesis ou contact_email requis..."). */
function formatApiErrorMessage(message: unknown): string {
  if (typeof message === "string") return message
  if (Array.isArray(message)) {
    return message
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : String(item)))
      .join(" ")
  }
  return "La complétion du profil a échoué."
}