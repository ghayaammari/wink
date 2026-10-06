```
C-11 sur 1 statuts du coffre-fort (modèle réel)
====================================================================================================
  statuts_8443a526-d720-437e-951c-c55697ee 51 blocs · 4 règles
     PLAN : 3 appel(s) de détection, budget 18000 caractères
       appel 1: blocs 0..39 (40 blocs, 15717 caractères)
       appel 2: blocs 0..50 (37 blocs, 17280 caractères)
       appel 3: blocs 26..50 (25 blocs, 16626 caractères)
     requête réelle : 17898 caractères (consigne comprise) ≈ 5966 jetons
     requête réelle : 19461 caractères (consigne comprise) ≈ 6487 jetons
     requête réelle : 18807 caractères (consigne comprise) ≈ 6269 jetons
     document tel quel : 2 contradiction(s) prouvée(s), 1 refusée(s) faute de preuve
       · règle='specifique'
           Transfert par le Président sans ra « Il peut être transféré en tout autre endroit du territoire français par décision du Président, qui est habilit »
           Modalités des décisions collective « Les décisions collectives des associés sont prises à la majorité des voix dont disposent les associés présents »
           texte du modèle : « Modification des statuts : Président seul vs majorité » (8 mots) | confiance=haute
           message brut : Le premier passage indique que le Président peut, par sa seule décision, modifier les statuts. Le second passage indique que les décisions collectives, dont les modifications statutaires, doivent être prises à la majorité des voix des associés. Ainsi, les deux passages donnent des règles incompatibles sur qui peut modifier les statuts.
           garde : aucune, texte conservé
       · règle=None
           6.1 Apports en numéraire           « ghaya ammari apporte à la Société une somme totale de (somme non renseignée) euros correspondant à (nombre d'a »
           Capital social                     « Il est divisé en (nombre d'actions non renseigné) actions de 20 000£ euros de valeur nominale chacune, partiel »
           texte du modèle : « Libération des actions : totale vs partielle » (7 mots) | confiance=haute
           message brut : Le passage sur le capital social indique que les actions sont "partiellement libérées". Le passage sur les apports en numéraire indique que les actions souscrites sont "entièrement libérées". Les deux descriptions sont incompatibles quant au degré de libération des actions.
           garde : aucune, texte conservé
     4 appel(s) · 105s · 2 anomalie(s) rapportée(s)
     jetons mesurés pour cette passe : 14974 en entrée + 6112 en sortie
     détail du périmètre : Document trop long pour un seul appel au modèle : lu en 3 appels, chacun sur deux lots de clauses, de sorte que deux clauses quelconques soient comparées ensemble. Une contradiction qui met en jeu trois clauses réparties dans trois lots différents n'est pas détectée ; 1 signalement(s) du modèle écarté(s) faute de citation vérifiable.
     -> bloquant  moyenne  Modification des statuts : Président seul vs majorité
        Le premier passage indique que le Président peut, par sa seule décision, modifier les statuts. Le second passage indique que les décisions collectives, dont les
        règle : Quand deux clauses portent sur le même sujet, celle qui vise un cas précis l'emporte sur celle qui pose une règle générale. Une clause générale ne s'étend pas à
        emplacement 1 : Article 4 - . Siège social › Transfert par le Président sans ratification (page 2)
        emplacement + : Article 28 - . Modalités des décisions collectives des associés (page 7)
        note : « Il peut être transféré en tout autre endroit du territoire français par décision du Président, qui est habilité à modifier les statuts en conséquence. » — Article 4 - . Siège social › Transfert par le Président sans ratification (page 2)
        note : « Les décisions collectives des associés sont prises à la majorité des voix dont disposent les associés présents ou représentés hormis celles soumises à l'accord unanime des associés en vertu de dispositions légales particulières et celles visées au paragraphe 6 ci-dessous. » — Article 28 - . Modalités des décisions collectives des associés (page 7)
        incertitude : Il se peut que le passage sur les décisions collectives ne vise pas explicitement les modifications statutaires, ce qui affaiblirait la cont
     -> important faible   Libération des actions : totale vs partielle
        Le passage sur le capital social indique que les actions sont "partiellement libérées". Le passage sur les apports en numéraire indique que les actions souscrit
        règle : L'entrepreneur peut vérifier le nombre exact d'actions et le montant total libéré indiqué dans l'article 6.1 et le comparer avec la répartition du capital socia
        emplacement 1 : Article 6 - . Apports › 6.1 Apports en numéraire (page 3)
        emplacement + : Article 7 - . Capital social (page 4)
        note : « bloc répété pour chaque associé dont type_apport='numeraire' : le patron ci-après) 6.1 Apports en numéraire ghaya ammari apporte à la Société une somme totale de (somme non renseignée) euros correspondant à (nombre d'actions non renseigné) actions de (valeur nominale non renseignée) euros de valeur nominale chacune, entièrement souscrites et intégralement libérées. » — Article 6 - . Apports › 6.1 Apports en numéraire (page 3)
        note : « Il est divisé en (nombre d'actions non renseigné) actions de 20 000£ euros de valeur nominale chacune, partiellement libérées et de même catégorie. » — Article 7 - . Capital social (page 4)
        incertitude : Le terme "partiellement libérées" pourrait se référer à une partie du capital non encore libérée, tandis que les apports décrivent la libéra

====================================================================================================
DETECTION : contradiction injectée EN MÉMOIRE (la base n'est pas touchée)
  durée lue dans : Durée
  phrase ajoutée dans : Reprise des engagements accomplis pour le compte de la Société  « …La durée de la société est de cinquante ans à compter de son immatriculation.… »
     PLAN : 3 appel(s) de détection, budget 18000 caractères
       appel 1: blocs 0..39 (40 blocs, 15717 caractères)
       appel 2: blocs 0..50 (38 blocs, 17531 caractères)
       appel 3: blocs 27..50 (24 blocs, 16531 caractères)
     requête réelle : 17898 caractères (consigne comprise) ≈ 5966 jetons
     requête réelle : 19712 caractères (consigne comprise) ≈ 6570 jetons
     requête réelle : 18712 caractères (consigne comprise) ≈ 6237 jetons
     document modifié : 3 contradiction(s) prouvée(s), 0 refusée(s) faute de preuve
       · règle='redaction_ecrit'
           6.1 Apports en numéraire           « ghaya ammari apporte à la Société une somme totale de (somme non renseignée) euros »
           6.3 Récapitulation des apports for « Les apports en numéraire pour un montant total de : 0 euros »
           texte du modèle : « Apports indiqués vs total nul » (5 mots) | confiance=moyenne
           message brut : Le premier passage indique que chaque associé apporte une somme (non renseignée) à la société, ce qui suppose l’existence d’apports en numéraire. Le second passage affirme que le montant total des apports en numéraire est de 0 euro. Ces deux affirmations sont incompatibles concernant le montant des apports.
           garde : aucune, texte conservé
       · règle='specifique'
           Président                          « La révocation du Président peut être prononcée à tout moment par la collectivité des associés. »
           Révocation pour justes motifs      « La révocation du Président peut être prononcée en cas de justes motifs. »
           texte du modèle : « Révocation : tout moment vs juste motif » (7 mots) | confiance=haute
           message brut : Le premier passage indique que la collectivité des associés peut révoquer le Président à tout moment. Le second passage précise que la révocation ne peut intervenir qu’en cas de justes motifs. Les deux exigences sont incompatibles car l’une autorise une révocation immédiate sans condition, l’autre impose une condition de cause.
           garde : aucune, texte conservé
       · règle='specifique'
           Président                          « La révocation du Président peut être prononcée à tout moment par la collectivité des associés. »
           Délai de préavis de révocation     « La révocation est assortie d'un délai de préavis de 15 jours, qui commence à courir lors de la première présen »
           texte du modèle : « Révocation : immédiate vs préavis de 15 jours » (8 mots) | confiance=haute
           message brut : Le premier passage autorise la révocation du Président à tout moment, sans délai. Le second passage impose un préavis de quinze jours à compter de la notification. Ces deux dispositions s’excluent car l’une prévoit une prise d’effet immédiate, l’autre une période d’attente.
           garde : aucune, texte conservé
     3 appel(s) · 143s · 3 anomalie(s) rapportée(s)
     jetons mesurés pour cette passe : 14583 en entrée + 5455 en sortie
     détail du périmètre : Document trop long pour un seul appel au modèle : lu en 3 appels, chacun sur deux lots de clauses, de sorte que deux clauses quelconques soient comparées ensemble. Une contradiction qui met en jeu trois clauses réparties dans trois lots différents n'est pas détectée.
  RESULTAT : RATE (le modèle n'a pas relié la phrase injectée au reste)
     -> important moyenne  Apports indiqués vs total nul | Une clause claire et précise ne se réinterprète pas : son texte écrit prime sur une intent
        note : « bloc répété pour chaque associé dont type_apport='numeraire' : le patron ci-après) 6.1 Apports en numéraire ghaya ammari apporte à la Société une somme totale de (somme non renseignée) euros correspondant à (nombre d'actions non renseigné) actions de (valeur nominale non renseignée) euros de valeur nominale chacune, entièrement souscrites et intégralement libérées. » — Article 6 - . Apports › 6.1 Apports en numéraire (page 3)
        note : « 1o Les apports en numéraire pour un montant total de : 0 euros » — Article 6 - . Apports › 6.3 Récapitulation des apports formant le capital social (page 3)
     -> important moyenne  Révocation : tout moment vs juste motif | Quand deux clauses portent sur le même sujet, celle qui vise un cas précis l'emporte sur c
        note : « La révocation du Président peut être prononcée à tout moment par la collectivité des associés. » — Article 22 - . Président (page 4)
        note : « La révocation du Président peut être prononcée en cas de justes motifs. » — Article 22 - . Président › Révocation pour justes motifs (page 5)
     -> important moyenne  Révocation : immédiate vs préavis de 15 jours | Quand deux clauses portent sur le même sujet, celle qui vise un cas précis l'emporte sur c
        note : « La révocation du Président peut être prononcée à tout moment par la collectivité des associés. » — Article 22 - . Président (page 4)
        note : « La révocation est assortie d'un délai de préavis de 15 jours, qui commence à courir lors de la première présentation de la lettre recommandée avec accusé de réception notifiant la révocation. » — Article 22 - . Président › Délai de préavis de révocation (page 5)
====================================================================================================
BILAN : 7 appel(s) au modèle, 1 problème(s), 0 partie(s) NON TESTÉE(S) (ni réussies ni ratées)
JETONS MESURÉS : 29557 en entrée + 11567 en sortie = 41124 (21 % du quota journalier de 200000)
  estimation des seules requêtes de détection : ≈ 37496 jetons (à comparer à l'entrée mesurée, replis compris)
```
