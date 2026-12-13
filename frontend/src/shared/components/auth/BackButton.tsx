/** Lien « ← Retour » entre deux étapes d'un même écran d'authentification. */
export default function BackButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="self-start text-sm text-gray-500 hover:underline"
    >
      ← Retour
    </button>
  )
}
