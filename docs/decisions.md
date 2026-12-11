# Décisions techniques

## 2026-12-11 — Modèles d'entrée du solveur (V1, étape 1)

### Retenu
- **Grille horaire** : `TimeGrid` définit les jours travaillés (lundi à dimanche possibles) et les
  créneaux (`Period`) d'une journée, identiques chaque jour. Un `TimeSlot` est un couple
  (jour, index de créneau).
- **Blocs** : `Period.starts_block` marque le premier créneau après une pause (matin,
  après-midi). Une séance de plusieurs créneaux doit tenir dans un seul bloc : elle ne traverse
  jamais une pause. La validation refuse une `duration` plus grande que le plus grand bloc ;
  le solveur appliquera la contrainte par bloc à l'étape 2.
- **Besoin horaire** : `Lesson` = un groupe, une matière, un enseignant, avec
  `sessions_per_week` séances de `duration` créneaux consécutifs.
- **Indisponibilités** : un champ `unavailable` dans chaque ressource (enseignant, salle,
  groupe), plutôt qu'une entité séparée.
- **Salles** : une matière exige un type de salle (`room_kind`) ; une salle convient si son type
  correspond et si sa capacité couvre l'effectif du groupe.
- **Validation** : la cohérence entre entités (identifiants uniques, références, créneaux dans
  la grille, durée par rapport aux blocs, salle compatible) est vérifiée sur `Instance`, qui
  remonte toutes les erreurs en une seule fois. La faisabilité globale (charge d'un enseignant
  supérieure à ses créneaux libres, etc.) relève du diagnostic du solveur, pas de la validation.

### Reporté à plus tard
- **TP en demi-groupe** : découper un groupe en sous-groupes pour certaines matières.
- **Séances à plusieurs enseignants** (co-animation).
- **Créneau ou salle fixés manuellement** pour une séance (pré-affectation).
- **Préférences** (vœux des enseignants, pas de trous) : contraintes souples de l'étape 3.

## 2026-12-11 — Solveur CP-SAT, contraintes dures (V1, étape 2)

### Retenu
- **Domaine filtré d'abord** (`solver/domain.py`) : on ne crée une variable que pour un placement
  (jour, créneau de début, salle) déjà possible — séance contenue dans un bloc, salle compatible
  (type et capacité), aucun créneau couvert indisponible pour l'enseignant, le groupe ou la salle.
- **Une variable booléenne par placement, sans index de séance** : les séances d'une même lesson
  sont interchangeables et au plus une par jour, donc une séance est identifiée par son jour.
  La symétrie entre séances disparaît par construction (plutôt qu'avec des contraintes d'ordre),
  avec `sessions_per_week` fois moins de variables. L'index de séance est attribué après la
  résolution, dans l'ordre chronologique.
- **Contraintes** : somme des placements d'une lesson = `sessions_per_week` ; au plus un placement
  par lesson et par jour ; `AddAtMostOne` par (enseignant | groupe | salle, jour, créneau) sur les
  placements qui couvrent ce créneau. Pas d'objectif à cette étape.
- **Reproductibilité** : `seed` n'assure un résultat identique qu'avec `num_workers=1`.
- **Vérificateur indépendant** (`solver/verify.py`) : il ne dépend ni d'OR-Tools ni de
  `solver/domain.py` et recalcule tout depuis les données brutes (y compris les blocs à partir de
  `starts_block`). Un bug du filtrage ou du modèle ne peut donc pas se masquer lui-même.
- **Tests aléatoires en « solution plantée »** : le générateur construit d'abord un EDT valide,
  puis en déduit les lessons et les indisponibilités. Chaque instance est faisable par
  construction : le test exige que toutes soient résolues et vérifiées.

## 2026-12-11 — Contraintes souples et score de qualité (V1, étape 3)

### Critères (pénalités minimisées, contraintes dures inchangées)
| Critère | Unité pénalisée | Poids par défaut |
|---|---|---|
| Trous des groupes | créneau libre entre deux séances du groupe, même jour | 10 |
| Trous des enseignants | idem pour un enseignant | 6 |
| Jours de présence | jour où l'enseignant a au moins une séance | 8 |
| Vœux (`Teacher.avoid`) | créneau de séance placé sur un créneau évité | 4 |
| Étalement | deux séances d'une lesson sur des jours consécutifs de la semaine | 2 |

- **Trou** : compté sur toute la journée. Un créneau libre entre une séance du matin et une
  séance de l'après-midi est un trou ; la pause déjeuner seule n'en est pas un (ce n'est pas un
  créneau).
- **Jours consécutifs** : voisins dans la semaine (lundi-mardi, …, samedi-dimanche) ; pas de
  bouclage dimanche-lundi.
- **`avoid`** : créneaux possibles mais non souhaités, disjoints de `unavailable`.

### Poids
- Les poids par défaut sont **provisoires** : ils seront calibrés avec un établissement pilote, et
  seront réglables dans l'interface plus tard. Ils vivent dans `Weights`, champ optionnel
  d'`Instance`.
- Poids 0 = critère ignoré : aucune variable ni contrainte créée, absent du rapport.

### Modélisation
- L'occupation d'un créneau par une ressource est la somme des placements qui le couvrent
  (0/1 grâce aux contraintes dures) : pas de variable dédiée.
- Chaque pénalité ne reçoit que des bornes inférieures ; la minimisation la ramène à sa vraie
  valeur. Conséquence : à l'optimum, `objective_value == score().total` ; sinon
  `objective_value >= score().total`.
- Trous : variables « occupé avant » / « occupé après » par (ressource, jour, créneau), créées
  seulement entre le premier et le dernier créneau possibles.
- Vœux : coût directement sur les variables de placement, sans variable nouvelle.
- `score.py` recalcule tout depuis les données brutes, sans OR-Tools ni code partagé avec le
  modèle, comme `verify.py`.

## 2026-12-11 — Décomposition créneau / salle (V1, après l'étape 4)

Le benchmark de l'étape 4 a montré que le modèle direct (une variable par cours, jour, début
et salle) passe mal à l'échelle sur la taille L : environ 110 000 variables, et un gap d'environ
50 % après 120 s. Le détail est dans `docs/benchmarks.md`.

### Retenu
- **Phase 1 (créneaux)** : une variable par (cours, jour, début), sans salle. Les contraintes
  par salle sont remplacées par une **capacité exacte** (condition de Hall) :
  - Les salles compatibles avec une séance sont celles du bon type, de capacité au moins égale
    à l'effectif du groupe. Pour un type et un créneau donnés, ces ensembles sont emboîtés par
    capacité.
  - Hall se réduit donc à une inégalité par seuil c (les effectifs présents) : nombre de
    séances du type, d'effectif ≥ c, sur le créneau ≤ nombre de salles du type, libres sur ce
    créneau, de capacité ≥ c.
  - Un seuil qui a le même second membre que le seuil précédent est redondant, et il est omis.
  - Les indisponibilités de salle sont prises en compte créneau par créneau.
- **Phase 2 (salles)** : un petit modèle CP-SAT affecte les salles aux créneaux fixés. Une
  séance double garde la même salle sur ses deux périodes.
- **Aucune perte de qualité** : aucun critère du score ne dépend de la salle. La phase 1 est
  une relaxation du modèle direct, donc :
  - sa borne reste valide pour le modèle direct ;
  - un optimum de la phase 1 qui reçoit des salles est optimal pour le modèle direct.
- **Modes** : `solve(..., mode="auto" | "two_phase" | "direct")`, défaut `auto`.
  - `auto` : deux phases, puis repli si la phase 2 échoue. Le repli lance le modèle direct en
    indiquant les créneaux de la phase 1 (AddHint).
  - `two_phase` strict : en cas d'échec de la phase 2, renvoie `UNKNOWN` avec
    `reason="room_phase_failed"`.
  - `SolveResult` indique le mode réellement utilisé (`mode`), `fallback_used`, et `reason`
    pour un `UNKNOWN` (`time_limit` ou `room_phase_failed`). `Progress.mode` distingue les
    phases : après un repli, l'objectif peut remonter une fois.
- **Temps** : la phase 1 dispose de la limite moins une réserve de min(10 s, 10 %). La
  phase 2 et l'éventuel repli utilisent la réserve, plus le temps que la phase 1 n'a pas
  consommé.

### Limites connues
- **Risque du repli sur une grande instance** : sur L, le modèle direct trouve sa première
  solution en 7,5 à 11,5 s. Dans une réserve de 10 s, il peut donc ne rien trouver. Le résultat
  est alors `UNKNOWN` avec `reason="room_phase_failed"`. Le benchmark compte les replis. À
  surveiller ; une piste est de réparer la phase 1 (interdire la combinaison fautive et
  relancer) plutôt que de repartir du modèle direct.
- **L'exactitude repose sur l'emboîtement des salles compatibles** (type + capacité). Une
  future contrainte de salle (salle imposée, équipement particulier, salle préférée) casserait
  cet emboîtement. Il faudra alors une autre condition, ou passer par le modèle direct.
