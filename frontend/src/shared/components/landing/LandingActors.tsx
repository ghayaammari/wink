import ActorCard from "./ActorCard"
import Reveal from "./Reveal"

// Contenu limité à ce qui est réellement livré (voir docs/Wink_context_implemente.md).
const ACTORS = [
  {
    role: "Entrepreneur",
    problem: "Vous ne savez pas quelles démarches entreprendre ni quelles obligations s'appliquent à votre cas.",
    features: [
      "Plan d'action de 24 étapes",
      "Pacte de fondateurs, statuts et annonce légale",
      "Diagnostics de conformité",
      "Pitch deck",
      "Offres de financement et chercheurs recommandés",
    ],
  },
  {
    role: "Chercheur",
    problem: "Vous voulez faire connaître vos travaux et votre expertise auprès des entrepreneurs.",
    features: [
      "Import de vos travaux : ORCID, HAL/OpenAlex ou dépôt de PDF",
      "Profil avec résumés d'expertise générés",
      "Expertises passées",
      "Votre profil est recommandé aux startups qui ont un besoin scientifique",
    ],
  },
  {
    role: "Investisseur",
    problem: "Vous cherchez rapidement des startups qui correspondent à vos critères.",
    features: [
      "Profil et thèse d'investissement",
      "Publication de vos offres de financement",
      "Startups recommandées pour chaque offre, avec explication de la pertinence",
      "Liste des startups qui vous intéressent",
    ],
  },
]

// Disposition en triangle (écrans larges), sur 3 colonnes égales : Entrepreneur
// au centre en haut, Chercheur et Investisseur en dessous, à gauche et à droite
// (celui de droite légèrement plus bas). Empilées sur mobile.
const PLACEMENT = [
  "md:col-start-2 md:row-start-1",
  "md:col-start-1 md:row-start-2",
  "md:col-start-3 md:row-start-2 md:mt-8",
]

/** Présentation des 3 profils — mêmes libellés que RoleSelector (inscription). */
export default function LandingActors() {
  return (
    <section id="acteurs" className="scroll-mt-20 bg-mist-50 text-navy-900">
      <div className="mx-auto max-w-6xl px-4 py-20 md:py-28">
      <Reveal>
        <h2 className="max-w-2xl text-4xl font-light tracking-tight text-navy-900 md:text-5xl">
          Une plateforme, trois profils
        </h2>
        <p className="mt-4 max-w-xl text-navy-900/70">Chaque profil dispose de son propre espace, pensé pour son besoin.</p>
      </Reveal>

      <div className="mt-14 grid gap-6 md:grid-cols-3 md:gap-x-7 md:gap-y-10">
        {ACTORS.map((actor, index) => (
          <Reveal key={actor.role} delay={index * 0.12} className={PLACEMENT[index]}>
            <ActorCard index={index + 1} role={actor.role} problem={actor.problem} features={actor.features} />
          </Reveal>
        ))}
      </div>
      </div>
    </section>
  )
}
