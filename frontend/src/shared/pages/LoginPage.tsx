import { type FormEvent, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { ApiError, login, loginGoogle } from "../api/authApi"
import AuthButton from "../components/auth/AuthButton"
import AuthError from "../components/auth/AuthError"
import GoogleAuthButton from "../components/auth/GoogleAuthButton"
import AuthLayout from "../components/auth/AuthLayout"
import AuthStep from "../components/auth/AuthStep"
import BackButton from "../components/auth/BackButton"
import TextField from "../components/auth/TextField"
import { useAuth } from "../context/AuthContext"

type LoginStep = "method" | "email"

export default function LoginPage() {
  // Même pattern que SignupPage : un seul bloc affiché à la fois — choix de
  // la méthode, puis formulaire — pas de rôle à choisir ici (il vient déjà du
  // compte existant côté backend).
  const [step, setStep] = useState<LoginStep>("method")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const { setTokens } = useAuth()
  const navigate = useNavigate()

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      const tokens = await login({ email, password })
      setTokens(tokens)
      navigate("/")
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleGoogleSuccess(credential: string) {
    setError(null)
    try {
      const tokens = await loginGoogle({ id_token: credential })
      setTokens(tokens)
      navigate("/")
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    }
  }

  return (
    <AuthLayout
      title="Se connecter"
      brandTitle="Content de vous revoir."
      subtitle="Retrouvez votre espace Wink."
      footer={
        <>
          Pas encore de compte ?{" "}
          <Link to="/signup" className="font-medium text-coral-600 hover:underline">
            Créer un compte
          </Link>
        </>
      }
    >
      {step === "method" && (
        <AuthStep key="method">
          <GoogleAuthButton
            text="signin_with"
            onCredential={handleGoogleSuccess}
            onError={() => setError("La connexion Google a échoué.")}
          />

          <AuthButton variant="outline" onClick={() => setStep("email")}>
            Se connecter avec email
          </AuthButton>

          <AuthError message={error} />
        </AuthStep>
      )}

      {step === "email" && (
        <AuthStep key="email">
          <BackButton onClick={() => setStep("method")} />
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <TextField
              label="Mot de passe"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            <div className="text-right">
              <Link to="/forgot-password" className="text-xs text-coral-600 hover:underline">
                Mot de passe oublié ?
              </Link>
            </div>

            <AuthError message={error} />

            <AuthButton type="submit" loading={isSubmitting}>
              {isSubmitting ? "Connexion..." : "Se connecter"}
            </AuthButton>
          </form>
        </AuthStep>
      )}
    </AuthLayout>
  )
}
