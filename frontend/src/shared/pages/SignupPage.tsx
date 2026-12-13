import { type FormEvent, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { ApiError, type Role, signup, signupGoogle } from "../api/authApi"
import AuthButton from "../components/auth/AuthButton"
import AuthError from "../components/auth/AuthError"
import GoogleAuthButton from "../components/auth/GoogleAuthButton"
import AuthLayout from "../components/auth/AuthLayout"
import AuthStep from "../components/auth/AuthStep"
import BackButton from "../components/auth/BackButton"
import TextField from "../components/auth/TextField"
import RoleSelector from "../components/RoleSelector"
import { useAuth } from "../context/AuthContext"

type SignupStep = "role" | "method" | "email"

/** Phrase du panneau de marque selon le profil choisi (neutre tant qu'il n'est pas choisi). */
const BRAND_TITLES: Record<Role, string> = {
  entrepreneur: "Créez votre startup en toute conformité.",
  chercheur: "Faites connaître vos recherches aux startups.",
  investisseur: "Découvrez des startups conformes et vérifiées.",
}

export default function SignupPage() {
  // Un seul bloc affiché à la fois — rôle, puis méthode, puis formulaire —
  // plutôt que tout empiler sur la même page. `role` reste en mémoire même
  // après être passé à l'étape suivante, pour ne pas le perdre si l'utilisateur
  // revient en arrière avec "← Retour".
  const [step, setStep] = useState<SignupStep>("role")
  const [role, setRole] = useState<Role | null>(null)
  const [firstName, setFirstName] = useState("")
  const [lastName, setLastName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const { setTokens } = useAuth()
  const navigate = useNavigate()

  async function handleEmailSubmit(event: FormEvent) {
    event.preventDefault()
    if (!role) return

    setError(null)
    setIsSubmitting(true)
    try {
      const tokens = await signup({ email, password, role, first_name: firstName, last_name: lastName })
      setTokens(tokens)
      navigate("/")
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleGoogleSuccess(credential: string) {
    if (!role) return

    setError(null)
    try {
      const tokens = await signupGoogle({ id_token: credential, role })
      setTokens(tokens)
      navigate("/")
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    }
  }

  const subtitles: Record<SignupStep, string> = {
    role: "Quel est votre profil ?",
    method: "Comment souhaitez-vous vous inscrire ?",
    email: "Quelques informations suffisent.",
  }

  return (
    <AuthLayout
      title="Créer un compte"
      brandTitle={role ? BRAND_TITLES[role] : undefined}
      subtitle={subtitles[step]}
      footer={
        <>
          Déjà un compte ?{" "}
          <Link to="/login" className="font-medium text-coral-600 hover:underline">
            Se connecter
          </Link>
        </>
      }
    >
      {step === "role" && (
        <AuthStep key="role">
          <RoleSelector
            value={role}
            onChange={(newRole) => {
              setRole(newRole)
              setStep("method")
            }}
          />
        </AuthStep>
      )}

      {step === "method" && (
        <AuthStep key="method">
          <BackButton onClick={() => setStep("role")} />

          <GoogleAuthButton
            text="signup_with"
            onCredential={handleGoogleSuccess}
            onError={() => setError("La connexion Google a échoué.")}
          />

          <AuthButton variant="outline" onClick={() => setStep("email")}>
            S'inscrire avec email
          </AuthButton>

          <AuthError message={error} />
        </AuthStep>
      )}

      {step === "email" && (
        <AuthStep key="email">
          <BackButton onClick={() => setStep("method")} />
          <form onSubmit={handleEmailSubmit} className="flex flex-col gap-4">
            <div className="grid grid-cols-2 gap-3">
              <TextField
                label="Prénom"
                autoComplete="given-name"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                required
              />
              <TextField
                label="Nom"
                autoComplete="family-name"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                required
              />
            </div>
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <TextField
              label="Mot de passe (8 caractères minimum)"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
            />

            <AuthError message={error} />

            <AuthButton type="submit" loading={isSubmitting}>
              {isSubmitting ? "Création..." : "Créer mon compte"}
            </AuthButton>
          </form>
        </AuthStep>
      )}
    </AuthLayout>
  )
}
