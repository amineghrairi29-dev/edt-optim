# Benchmarks du solveur

Instances réalistes générées par `bench/realistic.py` (centre de formation tunisien, grille
lundi → samedi, 4 créneaux de 1h30, faisables par construction grâce à une solution plantée).

| Taille | Enseignants | Salles (dont lab_info) | Groupes |
|---|---|---|---|
| S | 8 | 6 (1) | 4 |
| M | 30 | 20 (6) | 15 |
| L | 60 | 35 (9) | 30 |

Reproduire : `cd backend && python -m bench.run` (environ 35 min, modes `auto` et `direct`). Seule la partie entre les
marqueurs `bench` est réécrite ; l'analyse ci-dessous est conservée.

> **Les temps dépendent de la machine** (processeur, nombre de cœurs, charge du moment) et
> CP-SAT en multi-thread n'est pas déterministe : deux exécutions sur la même machine peuvent
> donner des objectifs un peu différents. Les chiffres servent d'ordre de grandeur et de
> comparaison entre versions mesurées sur la même machine.

## Colonnes

- **Mode** : mode demandé (`auto` = deux phases avec repli, `direct` = modèle unique).
- **Repli** : `oui` si `auto` a dû repasser sur le modèle direct (phase salle impossible).
- **Variables / Contraintes** : du modèle qui choisit les créneaux.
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
_Mesuré le 2026-12-11 - limite 120 s, 8 workers, seeds 1, 2, 3, modes auto, direct._

Machine : Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, 16 cœurs logiques, Windows 11, Python 3.14.11, OR-Tools 9.15.6755.

| Taille | Seed | Mode | Repli | Séances | Variables | Contraintes | Construction (s) | 1re sol. (s) | Obj @10 s | Obj @30 s | Obj @120 s | Statut final | Borne | Gap | Score planté | verify |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S | 1 | auto | non | 50 | 1145 | 1271 | 0.0 | 0.1 | 166 | 166 | 166 | OPTIMAL | 166 | 0.0 % | 462 | OK |
| S | 1 | direct | non | 50 | 2953 | 1349 | 0.1 | 0.3 | 166 | 166 | 166 | OPTIMAL | 166 | 0.0 % | 462 | OK |
| S | 2 | auto | non | 51 | 1145 | 1285 | 0.0 | 0.1 | 152 | 152 | 152 | OPTIMAL | 152 | 0.0 % | 372 | OK |
| S | 2 | direct | non | 51 | 3180 | 1378 | 0.1 | 0.3 | 152 | 152 | 152 | OPTIMAL | 152 | 0.0 % | 372 | OK |
| S | 3 | auto | non | 53 | 1190 | 1284 | 0.0 | 0.1 | 154 | 154 | 154 | OPTIMAL | 154 | 0.0 % | 368 | OK |
| S | 3 | direct | non | 53 | 3478 | 1379 | 0.1 | 0.4 | 154 | 154 | 154 | OPTIMAL | 154 | 0.0 % | 368 | OK |
| M | 1 | auto | non | 186 | 4227 | 4494 | 0.2 | 0.3 | 552 | 548 | 548 | FEASIBLE | 510 | 6.9 % | 1468 | OK |
| M | 1 | direct | non | 186 | 29117 | 4917 | 0.4 | 4.0 | 730 | 596 | 572 | FEASIBLE | 416 | 27.3 % | 1468 | OK |
| M | 2 | auto | non | 194 | 4365 | 4517 | 0.1 | 0.3 | 572 | 556 | 542 | FEASIBLE | 522 | 3.7 % | 1556 | OK |
| M | 2 | direct | non | 194 | 31453 | 4923 | 0.6 | 3.9 | 710 | 590 | 572 | FEASIBLE | 484 | 15.4 % | 1556 | OK |
| M | 3 | auto | non | 192 | 4367 | 4558 | 0.2 | 0.4 | 596 | 562 | 548 | FEASIBLE | 510 | 6.9 % | 1574 | OK |
| M | 3 | direct | non | 192 | 32994 | 4999 | 0.7 | 5.6 | 724 | 616 | 584 | FEASIBLE | 512 | 12.3 % | 1574 | OK |
| L | 1 | auto | non | 387 | 8840 | 9142 | 0.4 | 0.9 | 1292 | 1190 | 1158 | FEASIBLE | 1056 | 8.8 % | 3154 | OK |
| L | 1 | direct | non | 387 | 109528 | 9938 | 2.4 | 12.5 | - | 1614 | 1334 | FEASIBLE | 616 | 53.8 % | 3154 | OK |
| L | 2 | auto | non | 389 | 8830 | 9230 | 0.4 | 1.0 | 1376 | 1246 | 1182 | FEASIBLE | 1072 | 9.3 % | 3212 | OK |
| L | 2 | direct | non | 389 | 113936 | 10023 | 2.4 | 11.6 | - | 1696 | 1314 | FEASIBLE | 576 | 56.2 % | 3212 | OK |
| L | 3 | auto | non | 390 | 8836 | 9078 | 0.4 | 1.0 | 1288 | 1232 | 1216 | FEASIBLE | 1034 | 15.0 % | 3290 | OK |
| L | 3 | direct | non | 390 | 107626 | 9843 | 2.4 | 12.7 | - | 1668 | 1328 | FEASIBLE | 624 | 53.0 % | 3290 | OK |

Replis sur le modèle direct : 0 / 9 runs auto.
<!-- bench:end -->

## Analyse

Mesures du 2026-12-11 (machine ci-dessus, limite 120 s, 8 workers). Chaque instance est
résolue deux fois, une fois par mode :

- `auto` : deux phases, créneaux puis salles, avec repli possible.
- `direct` : modèle unique, qui choisit le créneau et la salle ensemble.

Le détail est dans `docs/decisions.md`.

| Taille | Variables auto / direct | 1re sol. auto / direct | Obj @120 s auto / direct | Gap auto / direct |
|---|---|---|---|---|
| S | ≈ 1 150 / 3 000–3 500 | 0,1 s / 0,3–0,4 s | identiques (optimum prouvé) | 0 % / 0 % |
| M | ≈ 4 300 / 29 000–33 000 | 0,3–0,4 s / 3,9–5,6 s | 542–548 / 572–584 | 3,7–6,9 % / 12–27 % |
| L | ≈ 8 800 / 108 000–114 000 | 0,9–1,0 s / 11,6–12,7 s | 1158–1216 / 1314–1334 | 8,8–15 % / 53–56 % |

**Taille du modèle.** Le mode deux phases a environ 7 fois moins de variables sur M et
12 fois moins sur L. Le nombre de contraintes baisse un peu aussi : les contraintes de capacité
par seuil remplacent les contraintes par salle.

**Taille M (cible V1).** La cible est largement tenue.

- La première solution arrive en 0,3 s.
- À 10 s, l'objectif (552–596) vaut déjà celui du direct à 120 s (572–584).
- À 120 s, l'objectif est meilleur de 4 à 7 %, avec un gap de 4–7 %.

**Taille L.** C'est le changement principal de cette étape.

- La première solution arrive en 1 s, contre 12 s.
- À 30 s, l'objectif (1190–1246) est déjà meilleur que celui du direct à 120 s (1314–1334).
- À 120 s, l'objectif est meilleur de 8 à 13 %, avec un gap de 9–15 % au lieu de 53–56 %.

**Bornes.** Les bornes sont nettement plus fortes : 1034–1072 contre environ 600 sur L. Une
bonne partie de l'ancien gap venait donc de la faiblesse de la borne du modèle direct, et non
seulement de la qualité de la solution.

**Taille S.** Les deux modes prouvent le même optimum. Le mode deux phases y arrive en moins
d'une seconde, contre 10 à 45 s pour le direct (mesuré hors benchmark, voir les tests).

**Replis.** Aucun repli sur les 9 runs `auto` : la phase salle a toujours trouvé une
affectation, malgré les séances doubles des instances générées. Le risque reste documenté :
un repli sur une instance de taille L pourrait ne rien trouver dans la réserve de 10 s.

**Variabilité.** Le modèle direct a donné ici, sur M, des bornes de 416 à 512, contre 488 à
514 lors du benchmark précédent. CP-SAT en multi-thread n'est pas déterministe. Les ordres de
grandeur ci-dessus sont stables ; les chiffres exacts ne le sont pas.

**Conclusion.** Le mode `auto` (deux phases) devient le défaut. Le mode direct reste
disponible : il sert de référence dans les tests et de repli. Les tailles M et L sont
maintenant traitées confortablement dans la limite de 2 minutes.

## Taille U : publics emboîtés (étape A1)

Instance générée par `bench/university.py`, d'après l'analyse d'un emploi du temps publié par une
école de gestion publique (ordres de grandeur seulement ; tous les noms sont génériques) :

- grille du lundi au samedi, 6 créneaux de 1h30 en deux blocs de trois ; samedi après-midi
  fermé ;
- 85 groupes : 61 groupes de licence dans 23 sections (C de section en amphi, TD par groupe,
  TP par sous-groupe A / B en informatique, quelques CI, anglais des affaires en labo de
  langues) et 24 masters à un groupe (blocs de 3 h) ;
- 10 amphis, 21 salles, 8 salles TP, 1 labo de langues ; environ 150 enseignants.

Reproduire : `cd backend && python -m bench.run --sizes U --block u` (environ 12 min).

<!-- bench-u:start -->
_Mesuré le 2026-12-23 - limite 120 s, 8 workers, seeds 1, 2, 3, modes auto, direct._

Machine : Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, 16 cœurs logiques, Windows 11, Python 3.14.11, OR-Tools 9.15.6755.

| Taille | Seed | Mode | Repli | Séances | Variables | Contraintes | Construction (s) | 1re sol. (s) | Obj @10 s | Obj @30 s | Obj @120 s | Statut final | Borne | Gap | Score planté | verify |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U | 1 | auto | non | 770 | 34088 | 38036 | 0.9 | 2.3 | 3866 | 3064 | 2558 | FEASIBLE | 1904 | 25.6 % | 11106 | OK |
| U | 1 | direct | non | 770 | 309381 | 39227 | 6.9 | 36.6 | - | - | 4394 | FEASIBLE | 148 | 96.6 % | 11106 | OK |
| U | 2 | auto | non | 766 | 34193 | 38139 | 0.9 | 2.4 | 3818 | 3058 | 2578 | FEASIBLE | 1880 | 27.1 % | 11280 | OK |
| U | 2 | direct | non | 766 | 311312 | 39293 | 4.8 | 39.7 | - | - | 4598 | FEASIBLE | 166 | 96.4 % | 11280 | OK |
| U | 3 | auto | non | 766 | 33697 | 37768 | 1.3 | 4.9 | 4176 | 3060 | 2598 | FEASIBLE | 1904 | 26.7 % | 11248 | OK |
| U | 3 | direct | non | 766 | 305562 | 38911 | 4.9 | 34.1 | - | - | 3908 | FEASIBLE | 440 | 88.7 % | 11248 | OK |

Replis sur le modèle direct : 0 / 3 runs auto.
<!-- bench-u:end -->

**Lecture.**

- **Temps** : en mode `auto`, la première solution arrive en 2 à 5 s, contre 34 à 40 s pour le
  modèle direct (9 fois plus de variables).
- **Qualité** : à 120 s, l'objectif vaut 2558 à 2598, environ 4 fois moins que le planning
  planté (≈ 11 200). Le modèle direct reste 35 à 45 % moins bon.
- **Replis** : aucun, malgré les blocs de 3 h des masters ; le vérificateur ne relève aucun
  conflit.
- **Limite** : le gap reste autour de 26 % (9 à 15 % en taille L) et l'objectif baisse encore
  nettement entre 30 s et 120 s : la recherche n'a pas convergé. Une mesure plus longue suit.

### Run long : U, seed 1, mode auto, limite 600 s

_Mesuré le 2026-12-23 - 8 workers, même machine. Objectif et borne au dernier événement de
solution avant chaque instant (la borne n'est publiée qu'avec une solution)._

| Instant | Objectif | Borne | Gap |
|---|---|---|---|
| 30 s | 3094 | 1160 | 62.5 % |
| 120 s | 2654 | 1904 | 28.3 % |
| 300 s | 2458 | 1904 | 22.5 % |
| 600 s | 2324 | 1904 | 18.1 % |

Statut final FEASIBLE, 312 solutions améliorantes (la dernière à 586 s), aucun repli,
vérificateur OK.

- L'objectif progresse encore jusqu'à la fin : −7 % entre 120 s et 300 s, −5 % entre 300 s et
  600 s. Le gain de 120 s à 600 s est de 12 %.
- La borne plafonne à 1904 avant 120 s : tout le gain restant vient de meilleures solutions,
  pas d'une meilleure preuve. Le gap réel est donc probablement plus faible que 18 %.
- À 120 s, ce run donne 2654 contre 2558 dans le tableau ci-dessus (même seed) : avec
  8 workers, CP-SAT n'est pas déterministe, l'écart entre runs est de l'ordre de 4 %.

Reproduire : script ponctuel, non versionné (`solve(..., time_limit_s=600, mode=AUTO)` sur
`generate(Size.U, 1)`).

## Taille U-Q : séances par quinzaine et volumes (étape A2)

Même école que la taille U (mêmes groupes, salles, enseignants à la graine près), avec une
part réaliste de séances une semaine sur deux, comme dans l'emploi du temps analysé (environ
3,5 % des séances marquées Q) : une unité par master (blocs de 3 h une semaine sur deux) et le
dernier cours magistral des trois sections d'économie de L3 à un groupe. Les cours sont saisis
en heures par semestre (42, 21, 14 h, ou le double pour les blocs de 3 h) et convertis par la
table des rythmes par défaut.

Le cycle compte alors deux semaines : l'objectif et la borne couvrent A + B. Pour comparer avec
la taille U, il faut les diviser par 2 (score affiché = moyenne par semaine).

Reproduire : `cd backend && python -m bench.run --sizes U-Q --modes auto --block u-q`.

<!-- bench-u-q:start -->
_Mesuré le 2026-12-24 - limite 120 s, 8 workers, seeds 1, 2, 3, modes auto._

Machine : Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, 16 cœurs logiques, Windows 11, Python 3.14.11, OR-Tools 9.15.6755.

| Taille | Seed | Mode | Repli | Séances | Variables | Contraintes | Construction (s) | 1re sol. (s) | Obj @10 s | Obj @30 s | Obj @120 s | Statut final | Borne | Gap | Score planté | verify |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U-Q | 1 | auto | non | 770 | 37752 | 44817 | 1.0 | 3.1 | 8056 | 6354 | 5550 | FEASIBLE | 3588 | 35.4 % | 22134 | OK |
| U-Q | 2 | auto | non | 766 | 37275 | 43903 | 1.0 | 3.0 | 7650 | 5996 | 5158 | FEASIBLE | 3304 | 35.9 % | 21466 | OK |
| U-Q | 3 | auto | non | 766 | 36585 | 43435 | 1.1 | 3.3 | 8876 | 6286 | 5184 | FEASIBLE | 3468 | 33.1 % | 21676 | OK |

Replis sur le modèle direct : 0 / 3 runs auto.
<!-- bench-u-q:end -->

Lecture, ramenée à une semaine (objectif ÷ 2), face à la taille U mesurée dans les mêmes
conditions (120 s, auto) :

| Seed | U @120 s | U-Q @120 s ÷ 2 | Écart | Borne U | Borne U-Q ÷ 2 |
|---|---|---|---|---|---|
| 1 | 2558 | 2775 | +8 % | 1904 | 1794 |
| 2 | 2578 | 2579 | 0 % | 1880 | 1652 |
| 3 | 2598 | 2592 | 0 % | 1904 | 1734 |

- Les séances Q coûtent peu : à 120 s, deux graines sur trois donnent la même qualité par
  semaine ; la graine 1 reste 8 % au-dessus. Un run long de la graine 1 (300 s, mesuré à
  part avec `--time-limit 300 --checkpoints 30 120 300 --no-write`) donne 6550 / 5324 / 4816,
  soit 3275 / 2662 / 2408 par semaine, contre 3094 / 2654 / 2458 pour U aux mêmes instants :
  l'écart de la graine 1 à 120 s est surtout la variance d'un run (5550 puis 5324 au même
  instant, même graine).
- Le modèle grossit : environ 37 000 variables et 44 000 contraintes, contre 34 000 et
  38 000 (un cours Q a une variable par semaine et par départ ; les contraintes de conflit
  et de Hall existent pour A et pour B). La construction reste à 1 s, la première solution à
  3 s.
- Le gap affiché est plus large à 120 s (33 à 36 %, contre 26 % environ) : la borne par
  semaine est un peu plus basse (1650 à 1800 contre 1900), le solveur ayant deux semaines à
  prouver. À 300 s il revient à 25,6 %.
- Aucun repli sur le modèle direct, 0 violation au vérificateur sur tous les runs.

## Données réelles : EDT publié de l'école étudiée (phase B)

EDT du semestre 1 publié en PDF (une page par groupe), relu par `python -m pdf_extract`
(`docs/decisions.md`, phase B). Les données, le rapport détaillé et la table des pseudonymes
restent hors du dépôt ; seuls des chiffres agrégés figurent ici. Même machine que ci-dessus,
8 workers, mode auto.

**Extraction.** 85 pages, 961 séances distinctes (une séance commune à plusieurs groupes compte
une fois). 54 séances exclues (**5,6 %**) de l'instance **et** de l'EDT actuel : 31 hors de la
grille de six créneaux, 23 suivies par une partie de section ou par plusieurs sections.
Restent 907 séances (dont 22 par quinzaine), 794 cours, 185 enseignants, 43 salles,
47 sections, 85 groupes, 24 sous-groupes. 5 morceaux de cellule non lus. Non reconstruit :
effectifs (30 par groupe, 15 par sous-groupe), capacités (le plus grand public accueilli
aujourd'hui), indisponibilités, semaine A/B des séances Q.

**EDT actuel.** `verify()` : 2 conflits de salle (deux séances dans une même salle au même
créneau, comptés en semaine A et B). Score : 6236 par semaine.

**Comparaison** (par semaine ; Libre : contraintes connues ; Prudent : chaque enseignant
n'enseigne que les jours où il enseigne aujourd'hui) :

| Indicateur | Actuel | Libre 300 s | Prudent 300 s | Libre 600 s | Prudent 600 s |
|---|---|---|---|---|---|
| Score | 6236 | 2635 | 2466 | 2434 | 2376 |
| Trous par étudiant (moyenne) | 2,98 | 0 | 0 | 0 | 0 |
| Étudiants avec au moins un trou | 92 % | 0 % | 0 % | 0 % | 0 % |
| Jours de présence par étudiant | 5,64 | 5,69 | 5,39 | 5,58 | 5,51 |
| Jours de présence par enseignant | 2,07 | 1,79 | 1,59 | 1,67 | 1,55 |
| Trous par enseignant (moyenne) | 0,21 | 0,01 | 0,03 | 0,01 | 0 |
| Occupation des salles | 60,7 % | 60,9 % | 60,9 % | 60,9 % | 60,9 % |
| Périodes en créneau tardif (16h30–18h) | 54 | 95 | 95,5 | 96,5 | 91,5 |
| Périodes le samedi | 81 | 160 | 112 | 155 | 98 |
| dont samedi après-midi | 0 | 88 | 60 | 88 | 49 |
| Écart à la borne | – | 19 % | 7 % | 12 % | 4 % |

- Les trois EDT portent sur les mêmes 942 périodes de séance par semaine ; tous les EDT générés
  passent le vérificateur (0 violation), sans repli.
- Le score baisse de 58 à 62 % : plus aucun trou d'étudiant, des enseignants présents 0,3 à
  0,5 jour de moins par semaine.
- **Limite à lever avant toute présentation** : les EDT générés utilisent davantage le créneau
  de 16h30 et le samedi, en particulier le samedi après-midi, que l'école n'utilise jamais. Ni
  l'un ni l'autre n'est pénalisé par le score aujourd'hui : il faut des critères souples (ou
  une fermeture du samedi après-midi) avant de comparer à nouveau. Levée : voir ci-dessous.

### Avec samedi après-midi fermé et critères tardif et samedi

Samedi après-midi fermé (contrainte dure, `TimeGrid.closed`), critères `late_slot` et
`saturday` de poids 1 et 1 (`docs/decisions.md`). Mêmes séances, même machine, 8 workers.

**Calibrage des poids** (Libre, 300 s, un run par ligne ; cible : au plus 54 périodes en
créneau tardif et 81 le samedi, comme l'EDT actuel) :

| Poids tardif / samedi | Tardif | Samedi | Jours enseignant | Jours étudiant | Trous / étudiant | Score hors tardif et samedi | Écart à la borne |
|---|---|---|---|---|---|---|---|
| 0 / 0 | 73,5 | 93 | 1,71 | 5,53 | 0 | 2506 | 15 % |
| 1 / 0 | 23 | 82 | 1,74 | 5,58 | 0 | 2526 | 16 % |
| 0 / 1 | 96,5 | 19,5 | 1,76 | 5,19 | 0 | 2578 | 18 % |
| **1 / 1** | **25,5** | **30** | **1,81** | **5,33** | **0** | **2642** | **21 %** |
| 2 / 1 | 31 | 35 | 1,78 | 5,32 | 0 | 2614 | 21 % |
| 1 / 2 | 33 | 24 | 1,79 | 5,29 | 0 | 2636 | 21 % |
| 2 / 2 | 26,5 | 27 | 1,87 | 5,38 | 0 | 2728 | 25 % |
| 4 / 4 | 27 | 18 | 1,86 | 5,29 | 0,02 | 2758 | 27 % |
| 8 / 8 | 12 | 7 | 1,95 | 5,12 | 0,01 | 2908 | 33 % |
| 16 / 16 | 3 | 2 | 2,01 | 4,98 | 0,07 | 3113 | 36 % |

- La fermeture seule ne suffit pas (73,5 périodes tardives). Un seul des deux critères ne tient
  pas l'autre cible. **1 / 1** : les plus petits poids qui tiennent les deux, avec de la marge.
- Au-delà, le gain sur ces deux points coûte des jours de présence aux enseignants et laisse
  le solveur plus loin de sa borne en 300 s. Entre 1 / 1, 2 / 1 et 1 / 2, les écarts sont de
  l'ordre de la variation d'un run à l'autre.

**Comparaison** (par semaine ; le score total inclut désormais les deux critères, la ligne
« hors tardif et samedi » se compare au tableau précédent) :

| Indicateur | Actuel | Libre 300 s | Prudent 300 s | Libre 600 s | Prudent 600 s |
|---|---|---|---|---|---|
| Score total | 6371 | 2722 | 2634,5 | 2591,5 | 2578,5 |
| dont hors tardif et samedi | 6236 | 2660 | 2553 | 2532 | 2514 |
| Trous par étudiant (moyenne) | 2,98 | 0 | 0,01 | 0 | 0 |
| Étudiants avec au moins un trou | 92 % | 0 % | 1 % | 0 % | 0 % |
| Jours de présence par étudiant | 5,64 | 5,44 | 5,33 | 5,32 | 5,14 |
| Jours de présence par enseignant | 2,07 | 1,81 | 1,64 | 1,74 | 1,62 |
| Trous par enseignant (moyenne) | 0,21 | 0,01 | 0,03 | 0,01 | 0,02 |
| Occupation des salles | 60,7 % | 60,9 % | 60,9 % | 60,9 % | 60,9 % |
| Périodes en créneau tardif (16h30–18h) | 54 | 33 | 41,5 | 31,5 | 40,5 |
| Périodes le samedi | 81 | 29 | 40 | 28 | 24 |
| dont samedi après-midi | 0 | 0 | 0 | 0 | 0 |
| Écart à la borne | – | 22 % | 11 % | 18 % | 9 % |

- **Les quatre EDT générés font mieux que l'EDT actuel en créneau tardif et le samedi**, et
  aucun ne place de séance le samedi après-midi. Tous passent le vérificateur, sans repli.
- Prix de ces deux points : score hors tardif et samedi de 2434 à 2532 (Libre 600 s) et de
  2376 à 2514 (Prudent 600 s), soit 4 à 6 % ; 0,07 jour de présence de plus par enseignant.
  Le gain sur l'EDT actuel reste de 57 à 60 % du score hors ces deux critères (59 à 60 %
  à 600 s), sans trou d'étudiant.

### Stabilité : 3 graines de solveur

Chaque configuration est relancée avec les graines 0, 1 et 2 (la graine 0 est le run des
tableaux ci-dessus). Chaque case : moyenne (min–max) des trois runs. Avec 8 workers, deux runs
de même graine ne sont pas identiques non plus : l'étendue mesure la variation d'un run à
l'autre. La même commande régénère ces tableaux dans le rapport privé (section 6) :
`python -m pdf_extract PDF --seeds 0 1 2 --weights 1:1 2:1 1:2` (valeurs par défaut ;
`--reuse` garde les runs déjà enregistrés).

**Comparaison** (poids tardif 1, samedi 1 ; EDT actuel : score hors tardif et samedi 6236,
54 périodes tardives, 81 le samedi, 2,07 jours de présence par enseignant) :

| Indicateur | Libre 300 s | Prudent 300 s | Libre 600 s | Prudent 600 s |
|---|---|---|---|---|
| Score total | 2687,3 (2648,0–2722,0) | 2649,7 (2610,5–2704,0) | 2574,8 (2551,5–2591,5) | 2586,5 (2578,5–2600,5) |
| dont hors tardif et samedi | 2624,0 (2588,0–2660,0) | 2574,0 (2538,0–2631,0) | 2512,7 (2486,0–2532,0) | 2517,0 (2514,0–2520,0) |
| Trous par étudiant | 0,00 (0,00–0,00) | 0,01 (0,00–0,03) | 0,00 (0,00–0,00) | 0,01 (0,00–0,02) |
| Étudiants avec au moins un trou | 0 % (0 %–0 %) | 1 % (0 %–3 %) | 0 % (0 %–0 %) | 1 % (0 %–2 %) |
| Jours de présence par étudiant | 5,36 (5,28–5,44) | 5,38 (5,27–5,53) | 5,35 (5,32–5,40) | 5,28 (5,14–5,46) |
| Jours de présence par enseignant | 1,79 (1,77–1,81) | 1,65 (1,63–1,68) | 1,72 (1,70–1,74) | 1,62 (1,61–1,62) |
| Trous par enseignant | 0,01 (0,01–0,02) | 0,03 (0,03–0,03) | 0,01 (0,01–0,02) | 0,02 (0,02–0,03) |
| Occupation des salles | 60,9 % (60,9 %–60,9 %) | 60,9 % (60,9 %–60,9 %) | 60,9 % (60,9 %–60,9 %) | 60,9 % (60,9 %–60,9 %) |
| Périodes en créneau tardif (16h30–18h) | 36,0 (33,0–39,0) | 36,3 (32,0–41,5) | 33,8 (31,5–35,5) | 38,2 (34,5–40,5) |
| Périodes le samedi | 27,3 (21,0–32,0) | 39,3 (37,0–41,0) | 28,3 (26,0–31,0) | 31,3 (24,0–41,0) |
| dont samedi après-midi | 0,0 (0,0–0,0) | 0,0 (0,0–0,0) | 0,0 (0,0–0,0) | 0,0 (0,0–0,0) |
| Écart à la borne | 21 % (19 %–22 %) | 11 % (10 %–13 %) | 17 % (16 %–18 %) | 9 % (9 %–9 %) |

- Les 12 runs passent le vérificateur, sans repli. **Chacun** fait mieux que l'EDT actuel sur
  les deux points : au plus 41,5 périodes tardives (54 aujourd'hui) et 41 le samedi (81),
  aucune le samedi après-midi.
- Conclusions stables d'une graine à l'autre : (presque) aucun trou d'étudiant, enseignants
  présents 1,61 à 1,81 jour par semaine (2,07 aujourd'hui), score hors tardif et samedi
  inférieur de 58 à 60 % en moyenne à celui de l'EDT actuel.

**Calibrage** (Libre, 300 s, 3 graines par ligne) :

| Poids | Tardif | Samedi | Jours enseignant | Jours étudiant | Trous / étudiant | Trous enseignant | Score hors tardif/samedi | Écart à la borne |
|---|---|---|---|---|---|---|---|---|
| 1 / 1 | 36,0 (33,0–39,0) | 27,3 (21,0–32,0) | 1,79 (1,77–1,81) | 5,36 (5,28–5,44) | 0,00 (0,00–0,00) | 0,01 (0,01–0,02) | 2624 (2588–2660) | 21 % (19 %–22 %) |
| 2 / 1 | 24,3 (22,0–28,5) | 39,7 (35,0–48,0) | 1,79 (1,75–1,82) | 5,43 (5,35–5,58) | 0,00 (0,00–0,00) | 0,01 (0,01–0,01) | 2620 (2560–2654) | 21 % (19 %–22 %) |
| 1 / 2 | 32,3 (26,5–37,5) | 26,7 (21,0–32,0) | 1,81 (1,78–1,85) | 5,32 (5,27–5,41) | 0,00 (0,00–0,00) | 0,02 (0,00–0,05) | 2666 (2612–2695) | 22 % (21 %–24 %) |

- Sur le coût (jours de présence, trous, score hors tardif et samedi), les étendues des trois
  réglages se recouvrent : leurs écarts sont du bruit.
- Le rapport des poids déplace seulement le compromis entre les deux critères : 2 / 1 donne
  moins de périodes tardives et plus de samedi que 1 / 1, avec des étendues disjointes
  (tardif 22–28,5 contre 33–39, samedi 35–48 contre 21–32). 1 / 2 et 1 / 1 ne se distinguent
  sur aucun indicateur.
- **1 / 1 est retenu** : même coût, les deux cibles tenues avec de la marge dans chaque run,
  pas de préférence entre les deux critères. 2 / 1 reste un réglage valable si l'école tient
  davantage à libérer la fin de journée que le samedi.

## Contraintes en langage naturel (Ollama)

Mesuré le 2026-12-27 sur le code `e01a118` : jeu `data/nlp/eval.jsonl` (143 phrases : 55 FR,
28 arabe, 23 darija en lettres arabes, 37 darija en lettres latines), Ollama 0.40 local,
RTX 4050 portable (6 Go de mémoire vidéo), 16 Go de RAM, GPU libre, température 0,
raisonnement coupé. Reproduire :
`python -m nlp.eval --provider ollama --model qwen3.5:4b --json out.json` (`--model-only`
pour sauter les règles).

Une sortie **fausse** est un changement affirmé qui ne correspond pas à l'attendu ; une
**question** (nom ambigu, phrase non comprise) laisse l'admin décider et n'est pas une erreur.

| | Règles + qwen3.5:4b | Règles + qwen3.5:9b | qwen3.5:4b seul |
|---|---|---|---|
| Exact | **133 / 143 (93 %)** | 132 / 143 (92 %) | 57 / 143 (40 %) |
| Sorties fausses | **0** | **0** | 53 |
| Questions au lieu de l'attendu | 10 | 6 | 33 |
| Erreurs du fournisseur | 0 | 5 | 0 |
| Phrases envoyées au modèle | 12 | 12 | 138 |
| Latence par appel, moyenne / max | 7,4 s / 11,3 s | 18,6 s / 25,9 s | 5,5 s / 13,5 s |

Par langue (exact / total) :

| Langue | Règles + 4b | Règles + 9b | 4b seul |
|---|---|---|---|
| Français | 52 / 55 | 51 / 55 | 28 / 55 |
| Arabe | 26 / 28 | 26 / 28 | 16 / 28 |
| Darija (lettres arabes) | 19 / 23 | 19 / 23 | 9 / 23 |
| Darija (lettres latines) | 36 / 37 | 36 / 37 | 4 / 37 |

Par type attendu (exact / total) :

| Type | Règles + 4b | Règles + 9b | 4b seul |
|---|---|---|---|
| Indisponibilité enseignant | 72 / 75 | 72 / 75 | 38 / 75 |
| Créneau à éviter | 10 / 11 | 10 / 11 | 5 / 11 |
| Fermer un créneau | 10 / 10 | 10 / 10 | 0 / 10 |
| Ouvrir un créneau | 4 / 4 | 4 / 4 | 0 / 4 |
| Retirer une salle | 7 / 7 | 7 / 7 | 7 / 7 |
| Poids d'un critère | 0 / 3 | 0 / 3 | 0 / 3 |
| Question : date précise | 11 / 11 | 11 / 11 | 0 / 11 |
| Question : nom ambigu | 2 / 4 | 2 / 4 | 2 / 4 |
| Question : nom inconnu | 3 / 3 | 3 / 3 | 3 / 3 |
| Question : jour hors grille | 4 / 4 | 4 / 4 | 0 / 4 |
| Question : non géré | 4 / 4 | 4 / 4 | 0 / 4 |
| Question : non compris | 6 / 7 | 5 / 7 | 2 / 7 |

- Les règles lisent seules 129 phrases sur 143, sans sortie fausse ; le modèle ne reçoit que
  le reste. Le modèle seul affirme 53 changements faux : il reste derrière les règles et le
  contrôle qui refuse un identifiant ou un type de changement absent de la phrase.
- **qwen3.5:4b est le défaut proposé** : même exactitude que le 9b après les règles, 2,5 fois
  plus rapide, et il tient dans la mémoire vidéo (3,2 Go). Le 9b (6,5 Go) déborde en mémoire
  centrale ; ses 5 erreurs sont des réponses 500 d'Ollama, qui plante en chargeant le modèle
  (erreur CUDA). Pour la même raison, la mesure « 9b seul » n'a pas pu aller au bout : le
  modèle ne se chargeait plus.
- Les 10 questions restantes (4b) : les 3 poids de critère (le modèle ne les propose pas), un
  nom de famille arabe court cité seul (4 phrases), un prénom porté par deux enseignants (2
  phrases : une question est posée, mais « non compris » au lieu de « nom ambigu ») et une
  phrase en darija latine.
