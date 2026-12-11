# EDT-Optim

Génération automatique d'emplois du temps sans conflit pour les centres de formation et les
écoles privées, avec un solveur OR-Tools CP-SAT.

## Contenu

- `backend/solver/` : le moteur. Modèles Pydantic, solveur CP-SAT (créneaux puis salles),
  score de qualité, vérificateur indépendant et CLI.
- `backend/app/` : l'API FastAPI et PostgreSQL. Elle gère la saisie des données d'un
  établissement, ainsi que l'import, l'export et la validation au format `Instance`.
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

La documentation de l'API est servie sur http://localhost:8000/docs.

Pour résoudre une instance en ligne de commande :
`python -m solver.cli ../data/samples/m.json --time-limit 60`.

## Qualité

```
pytest
ruff format --check . && ruff check . && mypy solver app tests bench
```
