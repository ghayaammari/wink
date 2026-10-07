/** Classes partagées des champs et choix des onboardings chercheur/investisseur.
 * Les champs restent volontairement sobres (même rendu que login/signup). */
export const ONBOARDING_INPUT_CLASS =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder:text-gray-400"

export const ONBOARDING_CHOICE_CLASS = (selected: boolean) =>
  `rounded-lg border px-3 py-2 text-left text-sm font-medium transition ${
    selected ? "border-navy-900 bg-mist-100 text-navy-900" : "border-gray-300 text-gray-700 hover:border-navy-900/40"
  }`
