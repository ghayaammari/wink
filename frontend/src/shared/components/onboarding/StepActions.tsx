interface StepActionsProps {
  /** Absent à la première étape : pas de retour possible. */
  onBack?: () => void
  primaryLabel: string
  isLoading?: boolean
  disabled?: boolean
}

/** Boutons "Retour" + action principale sous chaque étape. Le bouton principal
 * est de type submit : c'est le <form> parent qui décide si "continuer" ou
 * "terminer", pour que Entrée au clavier se comporte comme le clic. */
export default function StepActions({ onBack, primaryLabel, isLoading = false, disabled = false }: StepActionsProps) {
  return (
    <div className="flex items-center gap-6 pt-2">
      {onBack && (
        <button type="button" onClick={onBack} className="min-h-11 px-1 text-sm font-medium text-navy-900/70 hover:text-navy-900">
          ← Retour
        </button>
      )}
      <button
        type="submit"
        disabled={disabled || isLoading}
        className="rounded-lg bg-coral-500 px-4 py-2.5 text-sm font-semibold text-navy-900 transition hover:bg-coral-600 hover:text-white disabled:opacity-50"
      >
        {isLoading ? "Enregistrement..." : primaryLabel}
      </button>
    </div>
  )
}
