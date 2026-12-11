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
