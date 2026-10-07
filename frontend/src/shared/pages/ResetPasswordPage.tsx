import { type FormEvent, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { ApiError, resetPassword } from "../api/authApi"
import AuthButton from "../components/auth/AuthButton"
import AuthError from "../components/auth/AuthError"
import AuthLayout from "../components/auth/AuthLayout"
import AuthStep from "../components/auth/AuthStep"
import TextField from "../components/auth/TextField"

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get("token")
  const [newPassword, setNewPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [success, setSuccess] = useState(false)
  const navigate = useNavigate()

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!token) return

    setError(null)
    setIsSubmitting(true)
    try {
      await resetPassword({ token, new_password: newPassword })
      setSuccess(true)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Une erreur est survenue.")
    } finally {
      setIsSubmitting(false)
    }
  }

  // Cas limite : quelqu'un arrive sur /reset-password sans passer par le lien
  // reçu par email (favori, lien tronqué, copier-coller incomplet).
  if (!token) {
    return (
      <AuthLayout
        title="Lien invalide"
        subtitle="Aucun jeton trouvé dans l'adresse."
        footer={
          <Link to="/forgot-password" className="font-medium text-coral-600 hover:underline">
            Redemander un lien
          </Link>
        }
      >
        <span />
      </AuthLayout>
    )
  }

  if (success) {
    return (
      <AuthLayout title="Mot de passe mis à jour" subtitle="Vous pouvez maintenant vous connecter.">
        <AuthStep key="done">
          <AuthButton onClick={() => navigate("/login")}>Se connecter</AuthButton>
        </AuthStep>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Nouveau mot de passe" subtitle="Choisissez un mot de passe d'au moins 8 caractères.">
      <AuthStep key="form">
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <TextField
            label="Nouveau mot de passe"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
            minLength={8}
          />

          <AuthError message={error} />

          <AuthButton type="submit" loading={isSubmitting}>
            {isSubmitting ? "Mise à jour..." : "Réinitialiser le mot de passe"}
          </AuthButton>
        </form>
      </AuthStep>
    </AuthLayout>
  )
}
