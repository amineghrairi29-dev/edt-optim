# EDT-Optim

Génération automatique d'emplois du temps sans conflit pour les centres de formation et les
écoles privées, avec un solveur OR-Tools CP-SAT.

## Contenu

- `backend/solver/` : le moteur. Modèles Pydantic, solveur CP-SAT (créneaux puis salles),
  score de qualité, vérificateur indépendant et CLI.
- `backend/app/` : l'API FastAPI et PostgreSQL. Elle gère la saisie des données d'un
  établissement, ainsi que l'import, l'export et la validation au format `Instance`.
- `backend/worker/` : le worker Celery qui lance le solveur et publie la progression dans
  Redis (suivie par le navigateur en SSE).
- `backend/bench/` : un générateur d'instances réalistes et le benchmark
  (voir [docs/benchmarks.md](docs/benchmarks.md)).
- `data/samples/` : des jeux de données de test.
- `docs/decisions.md` : les décisions techniques.

## Démarrer

```
copy .env.example .env
docker compose up -d --wait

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

La documentation de l'API est servie sur http://localhost:8000/docs.

Pour résoudre une instance en ligne de commande :
`python -m solver.cli ../data/samples/m.json --time-limit 60`.

## Qualité

```
pytest
ruff format --check . && ruff check . && mypy solver app worker tests bench
```
