import { useState } from "react"
import { ONBOARDING_INPUT_CLASS } from "../../shared/components/onboarding/onboardingStyles"

interface ResearchDomainsInputProps {
  domains: string[]
  onChange: (domains: string[]) => void
}

/** Saisie de domaines de recherche sous forme de puces (Entrée ou "Ajouter"). */
export default function ResearchDomainsInput({ domains, onChange }: ResearchDomainsInputProps) {
  const [input, setInput] = useState("")

  function addDomain() {
    const trimmed = input.trim()
    // Évite les doublons silencieux plutôt que d'envoyer 2x la même valeur —
    // le backend gère l'unicité (UniqueConstraint) mais autant ne pas
    // multiplier des allers-retours d'erreur pour une saisie répétée.
    if (trimmed && !domains.includes(trimmed)) {
      onChange([...domains, trimmed])
    }
    setInput("")
  }

  return (
    <div>
      <div className="flex gap-2">
        <input
          type="text"
          placeholder="Ex : Intelligence artificielle"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault() // évite de soumettre le formulaire en entier
              addDomain()
            }
          }}
          className={ONBOARDING_INPUT_CLASS}
        />
        <button
          type="button"
          onClick={addDomain}
          className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 transition hover:border-navy-900/40"
        >
          Ajouter
        </button>
      </div>
      {domains.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {domains.map((domain) => (
            <li key={domain} className="flex items-center gap-1 rounded-full bg-mist-100 px-3 py-1 text-xs font-medium text-navy-900">
              {domain}
              <button
                type="button"
                onClick={() => onChange(domains.filter((d) => d !== domain))}
                aria-label={`Retirer ${domain}`}
                className="text-navy-900/50 hover:text-navy-900"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
