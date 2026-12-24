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

Une fois l'installation faite (ci-dessous), tout se lance d'une commande, depuis la racine :

```
.\dev.ps1          # Docker, puis l'API, le worker de calcul et l'interface, chacun dans sa fenêtre
.\dev-stop.ps1     # ferme ces fenêtres et arrête les conteneurs (-KeepDocker pour les garder)
```

`dev.ps1` vérifie d'abord que Docker Desktop tourne, que `.env`, `backend\.venv` et
`frontend\node_modules` existent et que les ports 8000 et 3000 sont libres ; il applique les
migrations avant de lancer l'API. Si Windows refuse les scripts :
`powershell -ExecutionPolicy Bypass -File .\dev.ps1`.

Installation (une fois) :

```
copy .env.example .env
docker compose up -d --wait --build    # PostgreSQL, Redis et le worker d'export (PDF, Excel)

cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Dans un autre terminal, le worker qui calcule les EDT :
`celery -A worker.celery_app worker --pool=solo --loglevel=info`
(ou, en conteneur : `docker compose --profile worker up -d --build`).

La documentation de l'API est servie sur http://localhost:8000/docs (`API_DOCS=false` la
retire, en production). `GET /health` donne l'état de la base, de Redis et des deux workers.

L'interface (Node 24 ou plus), l'API étant lancée sur le port 8000 :

```
cd frontend
npm ci
npm run dev                          # http://localhost:3000
```

Les appels `/api/*` passent par Next.js vers `http://127.0.0.1:8000` (`API_ORIGIN` pour
changer). Après un changement de l'API : `npm run api:schema && npm run api:types`
(environnement Python du backend activé).

Pour résoudre une instance en ligne de commande :
`python -m solver.cli ../data/samples/m.json --time-limit 60`.

## Qualité

```
pytest
ruff format --check .. && ruff check .. && mypy solver app worker tests bench   # ruff : tout le dépôt

cd frontend
npm run lint && npm run format:check && npm run typecheck && npm test
npm run test:e2e                     # PostgreSQL lancé ; API et interface démarrées par Playwright
```
