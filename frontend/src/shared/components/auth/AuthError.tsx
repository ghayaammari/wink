/** Message d'erreur des formulaires d'authentification (role="alert" : annoncé aux lecteurs d'écran). */
export default function AuthError({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p role="alert" className="text-sm text-red-600">
      {message}
    </p>
  )
}
