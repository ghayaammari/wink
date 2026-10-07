import { Building2, ClipboardCheck, FileText, Image, Layers, Lightbulb, MapPin, Rocket, Users, type LucideIcon } from "lucide-react"
import type { WizardStep } from "../context/OnboardingWizardContext"

/** Icône affichée dans le cercle de chaque étape. Séparé du contexte pour que
 * celui-ci reste de la logique pure, sans dépendance UI. */
export const WIZARD_STEP_ICONS: Record<WizardStep, LucideIcon> = {
  stage: Rocket,
  legal: Building2,
  description: FileText,
  sector_market: Layers,
  team_funding: Users,
  technology_value: Lightbulb,
  location: MapPin,
  public: Image,
  recap: ClipboardCheck,
}
