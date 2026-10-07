import Reveal from "./Reveal"

const STEPS = [
  {
    title: "Décrivez votre idée",
    text: "En texte libre ou en important un document : Wink en extrait les informations de votre projet.",
  },
  {
    title: "Suivez votre plan d'action",
    text: "24 étapes de création, déverrouillées au fil de votre avancement, avec une preuve à déposer à chaque étape.",
  },
  {
    title: "Rédigez et faites auditer vos documents",
    text: "Pacte de fondateurs, statuts et annonce légale guidés, puis contrôle de cohérence et de complétude.",
  },
  {
    title: "Évaluez votre conformité",
    text: "RGPD, AI Act, réglementation de votre secteur : obligations, score et rapport à télécharger.",
  },
  {
    title: "Préparez votre pitch et ouvrez-vous au réseau",
    text: "Pitch deck PowerPoint, offres de financement et chercheurs recommandés pour votre projet.",
  },
]

/** Parcours de l'entrepreneur en 5 étapes — le titre reste fixe pendant le défilement des étapes (écrans larges). */
export default function LandingSteps() {
  return (
    <section id="parcours" className="scroll-mt-20 border-y border-navy-900/10 bg-white text-navy-900">
      <div className="mx-auto grid max-w-6xl gap-12 px-4 py-20 md:grid-cols-[1fr_1.4fr] md:py-28">
        <div className="self-start md:sticky md:top-28">
          <Reveal>
            <h2 className="text-4xl font-light tracking-tight text-navy-900 md:text-5xl">Le parcours de l'entrepreneur</h2>
            <p className="mt-4 text-navy-900/70">De l'idée à la mise en relation, en cinq étapes.</p>
          </Reveal>
        </div>

        <ol>
          {STEPS.map((step, index) => (
            <li key={step.title} className="border-t border-navy-900/10 py-8 first:border-t-0 first:pt-0">
              <Reveal>
                <span className="text-sm text-coral-600">{String(index + 1).padStart(2, "0")}</span>
                <h3 className="mt-2 text-2xl font-light text-navy-900">{step.title}</h3>
                <p className="mt-2 max-w-md text-navy-900/70">{step.text}</p>
              </Reveal>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
