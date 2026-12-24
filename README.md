# EDT-Optim

Génération automatique d'emplois du temps sans conflit pour les centres de formation et les
écoles privées, avec un solveur OR-Tools CP-SAT.

## Contenu

- `backend/solver/` : le moteur. Modèles Pydantic, solveur CP-SAT (créneaux puis salles),
  score de qualité, vérificateur indépendant et CLI.
- `backend/app/` : l'API FastAPI et PostgreSQL. Elle gère la saisie des données d'un
  établissement, ainsi que l'import, l'export et la validation au format `Instance`.
- `backend/worker/` : le worker Celery qui lance le solveur et publie la progression dans
  Redis (suivie par le navigateur en SSE), et celui des exports.
- `backend/app/export/` : l'export d'un emploi du temps en PDF (WeasyPrint, A4 paysage,
  français et arabe) et en Excel, imprimé par le conteneur `exporter`.
- `frontend/` : l'interface Next.js (thème « Zellige », voir [docs/design.md](docs/design.md)) :
  saisie des enseignants, salles, groupes, matières et cours, grille horaire, poids,
  vérification, import / export JSON et Excel, génération animée et export de l'emploi du
  temps.
- `backend/bench/` : un générateur d'instances réalistes et le benchmark
  (voir [docs/benchmarks.md](docs/benchmarks.md)).
- `data/samples/` : des jeux de données de test.
- `docs/decisions.md` : les décisions techniques.

## Démarrer

Installation, lancement (`.\dev.ps1`), tests et contrôles de qualité : toutes les commandes
sont dans la section [Commandes de CLAUDE.md](CLAUDE.md#commandes), seule source tenue à jour.
