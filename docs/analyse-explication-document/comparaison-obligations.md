# Comparaison des obligations : manuel vs LLM

- Manuel : 16 obligations
- LLM (openai/gpt-oss-120b) : 17 obligations, 5 écartées, 0 rejetées (extrait introuvable)
- Appariées : 13 · seulement manuel : 3 · seulement LLM : 4

## Appariées

- (score 1.00) **Manuel** : Les statuts déterminent la forme de la société.
  **LLM** : Les statuts déterminent la forme.
- (score 0.94) **Manuel** : Les statuts déterminent la durée de la société, qui ne peut excéder quatre-vingt-dix-neuf ans.
  **LLM** : Les statuts déterminent la durée, qui ne peut excéder quatre‑vingt‑neuf ans.
- (score 1.00) **Manuel** : Les statuts déterminent la dénomination sociale.
  **LLM** : Les statuts déterminent la dénomination sociale.
- (score 1.00) **Manuel** : Les statuts déterminent le siège social.
  **LLM** : Les statuts déterminent le siège social.
- (score 1.00) **Manuel** : Les statuts déterminent l'objet social.
  **LLM** : Les statuts déterminent l'objet social.
- (score 0.88) **Manuel** : Les statuts déterminent le montant du capital social.
  **LLM** : Les statuts déterminent le capital social.
- (score 1.00) **Manuel** : Les statuts déterminent les apports de chaque associé.
  **LLM** : Les statuts déterminent les apports de chaque associé.
- (score 0.85) **Manuel** : Les statuts indiquent, pour chaque catégorie d'actions émises, le nombre d'actions, la nature des droits particuliers qui y sont attachés et la part de capital social qu'elle représente ou la valeur nominale des actions qui la composent.
  **LLM** : Les statuts indiquent, pour chaque catégorie d'actions émises, le nombre d'actions, la nature des droits particuliers attachés, ainsi que la part de capital ou la valeur nominale correspondante.
- (score 0.81) **Manuel** : Les statuts indiquent la forme des actions : exclusivement nominative, ou nominative ou au porteur.
  **LLM** : Les statuts précisent la forme des actions, soit exclusivement nominative, soit nominative ou au porteur.
- (score 0.61) **Manuel** : Les statuts prévoient les conditions de désignation du président, qui représente la société à l'égard des tiers.
  **LLM** : Les statuts désignent le président dans les conditions prévues.
- (score 0.85) **Manuel** : Les statuts déterminent les décisions qui doivent être prises collectivement par les associés, dans les formes et conditions qu'ils prévoient.
  **LLM** : Les statuts déterminent les décisions qui doivent être prises collectivement par les associés ainsi que les formes et conditions y afférentes.
- (score 0.85) **Manuel** : Les statuts contiennent des dispositions sur la répartition du résultat, la constitution de réserves et la répartition du boni de liquidation.
  **LLM** : Les statuts comprennent les dispositions relatives à la répartition du résultat, à la constitution de réserves et à la répartition du boni de liquidation.
- (score 0.71) **Manuel** : Les statuts indiquent l'identité de toutes les personnes, physiques ou morales, qui les ont signés ou au nom de qui ils ont été signés.
  **LLM** : Les statuts indiquent l'identité de toutes les personnes physiques ou morales ayant signé les statuts ou le projet de statuts.

## Seulement dans le manuel

- Les statuts déterminent les modalités de fonctionnement de la société.  _(sources : Code civil 1835)_
- Les statuts fixent les conditions dans lesquelles la société est dirigée.  _(sources : Code de commerce L227-5)_
- Les statuts contiennent des stipulations sur la composition, le fonctionnement et les pouvoirs des organes de la société.  _(sources : Code de commerce R224-2)_

## Seulement dans le LLM

- Les statuts fixent les conditions de direction, la composition, le fonctionnement et les pouvoirs des organes de la société.  _(sources : Code civil 1835, Code de commerce L227-5, Code de commerce R224-2)_
- Les statuts prévoient les conditions dans lesquelles les attributions dévolues aux assemblées générales extraordinaires et ordinaires en matière d'augmentation de capital sont exercées collectivement par les associés.  _(sources : Code de commerce L227-9)_
- Les statuts prévoient les conditions dans lesquelles les attributions dévolues aux assemblées générales extraordinaires et ordinaires en matière d'amortissement ou de réduction de capital sont exercées collectivement par les associés.  _(sources : Code de commerce L227-9)_
- Les statuts doivent être établis par écrit.  _(sources : Code civil 1835)_

## Écartées par le LLM (conditionnelles / facultatives)

- [Code de commerce L227-6] (facultative) Les statuts peuvent prévoir les conditions dans lesquelles une ou plusieurs personnes autres que le président, portant le titre de directeur général ou de directeur général délégué, peuvent exercer les pouvoirs confiés à ce dernier par le présent article.
- [Code de commerce R224-2] (conditionnelle) Les statuts prévoient, en cas de restriction à la libre négociation ou cession des actions, les conditions particulières auxquelles est soumis l'agrément des cessionnaires.
- [Code de commerce R224-2] (conditionnelle) Les statuts mentionnent l'identité des apporteurs en nature, l'évaluation de l'apport effectué par chacun de ceux‑ci et le nombre d'actions remises en contrepartie de l'apport.
- [Code de commerce R224-2] (conditionnelle) Les statuts indiquent l'identité des bénéficiaires d'avantages particuliers et la nature de ceux‑ci.
- [Code civil 1835] (facultative) Les statuts peuvent préciser une raison d'être.

## Rejetées par le LLM (extrait absent de l'article)

- (aucune)
