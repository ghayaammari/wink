import type { Role } from "../api/authApi"

const ROLES: { value: Role; label: string; hint: string }[] = [
  { value: "entrepreneur", label: "Entrepreneur", hint: "Je crée ma startup" },
  { value: "chercheur", label: "Chercheur", hint: "Je mène des recherches" },
  { value: "investisseur", label: "Investisseur", hint: "Je finance des startups" },
]

interface RoleSelectorProps {
  value: Role | null
  onChange: (role: Role) => void
}

/** Écran 1 du questionnaire — choix du rôle, partagé par signup email et Google.
 * Trois cartes en contour ; au survol/focus un fond indigo se déploie (même
 * langage visuel que les cartes de la landing). */
export default function RoleSelector({ value, onChange }: RoleSelectorProps) {
  return (
    <div role="radiogroup" aria-label="Je suis" className="flex flex-col gap-3">
      {ROLES.map((role) => {
        const selected = value === role.value
        return (
          <button
            key={role.value}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(role.value)}
            className="group relative flex items-center justify-between overflow-hidden border border-gray-300 bg-white p-5 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-coral-600"
          >
            <span
              aria-hidden="true"
              className={`absolute inset-0 bg-navy-900 transition-[clip-path] duration-500 ease-[cubic-bezier(0.76,0,0.24,1)] group-hover:[clip-path:inset(0_0_0_0)] group-focus-visible:[clip-path:inset(0_0_0_0)] motion-reduce:transition-none ${
                selected ? "[clip-path:inset(0_0_0_0)]" : "[clip-path:inset(0_100%_0_0)]"
              }`}
            />
            <span className="relative">
              <span className="block text-lg font-semibold text-gray-900 transition-colors duration-300 group-hover:text-white group-focus-visible:text-white motion-reduce:transition-none">
                <span className={selected ? "text-white" : ""}>{role.label}</span>
              </span>
              <span
                className={`block text-sm transition-colors duration-300 group-hover:text-white/80 group-focus-visible:text-white/80 motion-reduce:transition-none ${
                  selected ? "text-white/80" : "text-gray-500"
                }`}
              >
                {role.hint}
              </span>
            </span>
            <svg
              className={`relative h-5 w-5 transition-colors duration-300 group-hover:text-white group-focus-visible:text-white ${
                selected ? "text-white" : "text-coral-600"
              }`}
              fill="none"
              viewBox="0 0 24 24"
              strokeWidth={2}
              stroke="currentColor"
              aria-hidden="true"
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M7 17 17 7m0 0H8m9 0v9" />
            </svg>
          </button>
        )
      })}
    </div>
  )
}
