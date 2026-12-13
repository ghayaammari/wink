import { type FormEvent, useState } from "react"
import { Link } from "react-router-dom"
import { ApiError, forgotPassword } from "../api/authApi"
import AuthButton from "../components/auth/AuthButton"
import AuthError from "../components/auth/AuthError"
import AuthLayout from "../components/auth/AuthLayout"
import AuthStep from "../components/auth/AuthStep"
import TextField from "../components/auth/TextField"

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("")
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      // La réponse est volontairement générique (même si l'email n'existe pas) —
      // voir request_password_reset côté backend. Rien à faire de spécial ici.
      const res = await forgotPassword({ email })
      setMessage(res.detail)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Mot de passe oublié"
      subtitle="Entrez votre email, nous vous envoyons un lien pour le réinitialiser."
      footer={
        <Link to="/login" className="font-medium text-coral-600 hover:underline">
          Retour à la connexion
        </Link>
      }
    >
      {message ? (
        <AuthStep key="done">
          <p role="status" className="text-sm text-gray-700">
            {message}
          </p>
        </AuthStep>
      ) : (
        <AuthStep key="form">
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />

            <AuthError message={error} />

            <AuthButton type="submit" loading={isSubmitting}>
              {isSubmitting ? "Envoi..." : "Envoyer le lien"}
            </AuthButton>
          </form>
        </AuthStep>
      )}
    </AuthLayout>
  )
}
