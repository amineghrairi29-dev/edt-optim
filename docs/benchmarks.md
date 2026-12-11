# Benchmarks du solveur

Instances réalistes générées par `bench/realistic.py` (centre de formation tunisien, grille
lundi → samedi, 4 créneaux de 1h30, faisables par construction grâce à une solution plantée).

| Taille | Enseignants | Salles (dont lab_info) | Groupes |
|---|---|---|---|
| S | 8 | 6 (1) | 4 |
| M | 30 | 20 (6) | 15 |
| L | 60 | 35 (9) | 30 |

Reproduire : `cd backend && python -m bench.run` (environ 20 min). Seule la partie entre les
marqueurs `bench` est réécrite ; l'analyse ci-dessous est conservée.

> **Les temps dépendent de la machine** (processeur, nombre de cœurs, charge du moment) et
> CP-SAT en multi-thread n'est pas déterministe : deux exécutions sur la même machine peuvent
> donner des objectifs un peu différents. Les chiffres servent d'ordre de grandeur et de
> comparaison entre versions mesurées sur la même machine.

## Colonnes

- **Construction** : création du modèle CP-SAT (domaines, variables, contraintes), avant la
  recherche.
- **1re sol.** : temps de recherche jusqu'à la première solution valide.
- **Obj @t** : meilleur objectif trouvé au temps t de recherche (`-` : aucune solution encore).
- **Borne / Gap** : meilleure borne inférieure prouvée et écart relatif (objectif − borne) /
  objectif ; gap = 0 si l'objectif vaut 0.
- **Score planté** : score de la solution plantée par le générateur, comme référence d'une
  solution « faite à la main » faisable.
- **verify** : vérificateur indépendant sur la solution finale.

## Résultats

<!-- bench:start -->
_Mesuré le 2026-12-11 - limite 120 s, 8 workers, seeds 1, 2, 3._

Machine : Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, 16 cœurs logiques, Windows 11, Python 3.14.11, OR-Tools 9.15.6755.

| Taille | Seed | Séances | Variables | Contraintes | Construction (s) | 1re sol. (s) | Obj @10 s | Obj @30 s | Obj @120 s | Statut final | Borne | Gap | Score planté | verify |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S | 1 | 50 | 2953 | 1349 | 0.0 | 0.2 | 166 | 166 | 166 | OPTIMAL | 166 | 0.0 % | 462 | OK |
| S | 2 | 51 | 3180 | 1378 | 0.0 | 0.2 | 152 | 152 | 152 | OPTIMAL | 152 | 0.0 % | 372 | OK |
| S | 3 | 53 | 3478 | 1379 | 0.1 | 0.3 | 156 | 154 | 154 | OPTIMAL | 154 | 0.0 % | 368 | OK |
| M | 1 | 186 | 29117 | 4917 | 0.4 | 2.9 | 716 | 616 | 600 | FEASIBLE | 498 | 17.0 % | 1468 | OK |
| M | 2 | 194 | 31453 | 4923 | 0.5 | 2.9 | 688 | 592 | 558 | FEASIBLE | 488 | 12.5 % | 1556 | OK |
| M | 3 | 192 | 32994 | 4999 | 0.4 | 3.0 | 670 | 598 | 592 | FEASIBLE | 514 | 13.2 % | 1574 | OK |
| L | 1 | 387 | 109528 | 9938 | 1.4 | 7.6 | 2278 | 1544 | 1292 | FEASIBLE | 632 | 51.1 % | 3154 | OK |
| L | 2 | 389 | 113936 | 10023 | 1.4 | 7.5 | 2522 | 1520 | 1310 | FEASIBLE | 600 | 54.2 % | 3212 | OK |
| L | 3 | 390 | 107626 | 9843 | 1.5 | 11.5 | - | 1662 | 1264 | FEASIBLE | 712 | 43.7 % | 3290 | OK |
<!-- bench:end -->

## Analyse

Mesures du 2026-12-11 (machine ci-dessus, limite 120 s, 8 workers).

**Taille S.** Solution optimale prouvée en moins d'une seconde pour les trois seeds.

**Taille M (cible V1).** La cible est atteinte : il faut moins de 2 minutes pour 30
enseignants, 20 salles et 15 groupes.

- La première solution valide arrive en environ 3 s.
- À 30 s, l'objectif est déjà à 1–10 % de sa valeur finale (592–616 contre 558–600 à 120 s).
- La solution finale est environ 2,6 fois meilleure que la solution plantée (1468–1574).
- L'optimalité n'est pas prouvée : le gap reste à 12–17 %. Une partie de ce gap vient
  probablement de la borne inférieure, qui est faible (les critères souples ne sont modélisés
  que par des bornes inférieures).

**Taille L.** Le solveur est plus lent sur cette taille. Pour environ 2 fois plus de séances
que M, le modèle a 3,5 fois plus de variables (≈ 110 000 contre ≈ 31 000).

- La première solution arrive entre 7,5 et 11,5 s. Pour le seed 3, aucune solution n'existe
  encore à 10 s.
- L'objectif baisse encore fortement entre 30 s et 120 s (de 1520–1662 à 1264–1310, soit
  −15 à −24 %) : la recherche n'a pas convergé.
- Le gap est de 44–54 %.

Le modèle crée une variable par candidat (cours, jour, début, salle). Le nombre de salles
compatibles multiplie donc la taille du modèle, et ce facteur grossit avec l'établissement.

## Piste pour l'étape suivante (à valider)

Séparer le choix du créneau du choix de la salle :

1. **Phase créneau.** Une variable par (cours, jour, début), sans salle. Une contrainte de
   capacité par type de salle et par créneau garantit que le nombre de cours de ce type
   placés sur le créneau ne dépasse pas le nombre de salles de ce type disponibles. Les
   critères souples ne dépendent pas de la salle et restent identiques.
2. **Phase salle.** Pour chaque créneau, les cours sont affectés aux salles. C'est une
   affectation (matching biparti), petite et rapide.

Pour L, on s'attend à environ 1/9 des variables actuelles : l'ordre de grandeur des salles
compatibles par cours. Deux points restent à valider :

- **Indisponibilités de salles.** Avec des salles indisponibles sur certains créneaux, la
  capacité par type ne suffit plus toujours (condition de Hall). Il faudrait alors un
  contrôle ou une coupe supplémentaire, ou un repli sur le modèle actuel.
- **Séances doubles.** Une séance double doit garder la même salle sur ses deux périodes.

Le vérificateur indépendant reste inchangé et contrôle le résultat final.
