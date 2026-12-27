# CLAUDE.md — EDT-Optim

## Le projet
Plateforme web qui génère automatiquement les emplois du temps (EDT) des centres de formation
et écoles privées en Tunisie. L'administration saisit enseignants, salles, groupes, matières et
contraintes ; un solveur calcule un EDT sans aucun conflit ; l'utilisateur l'ajuste ensuite à la main.

- Utilisateur principal : l'administration (sur PC, navigateur).
- Enseignants et étudiants : consultation, d'abord en web responsive, puis en PWA (V2), puis app mobile (V3).
- Objectif : un produit vendable par abonnement (prix en dinars) et un projet de portfolio de haut niveau.

## Langue
- Le porteur écrit en darija tunisienne : répondre en darija, termes techniques en français/anglais.
- Code, noms, commits : anglais. Documentation du dépôt : français.
- Interface du produit : français et arabe (RTL).

## Stack (verrouillée — ne rien ajouter sans en discuter)
- Moteur : Python 3.14, Google OR-Tools (CP-SAT)
- Backend : FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic, PostgreSQL
- Traitements longs : Redis + Celery ; progression vers le navigateur en SSE
- Exports : WeasyPrint + Jinja2 (PDF, dans le conteneur `exporter`), openpyxl (Excel)
- Frontend : Next.js + TypeScript, Tailwind, shadcn/ui, Framer Motion, dnd-kit, next-intl (FR/AR, RTL)
- IA (V2) : API LLM avec sorties JSON structurées, validées par Pydantic
- Qualité : pytest, ruff, mypy, Playwright ; Docker Compose ; GitHub Actions

## Règles d'architecture (non négociables)
1. Seul le solveur produit un EDT. L'IA traduit et explique, elle ne génère jamais un planning.
2. Les contraintes dures (aucun conflit enseignant / salle / groupe) sont garanties par le solveur, jamais corrigées après coup.
3. L'API ne lance jamais un calcul dans une requête HTTP : elle crée un job pour le worker.
4. Toute contrainte passe par un modèle Pydantic typé avant d'atteindre le solveur.
5. `backend/solver/` ne dépend ni de FastAPI ni de la base : entrée et sortie en objets Python, testable seul.
6. Chaque résultat du solveur est contrôlé par un vérificateur indépendant (zéro conflit).

## Arborescence cible
```
backend/
  solver/    moteur CP-SAT pur (modèles, contraintes, score, vérificateur, CLI)
  app/       API FastAPI
  worker/    tâches Celery
  tests/
frontend/    Next.js
data/samples/ jeux de données de test (anonymisés)
docs/        décisions et notes techniques
```

## Ordre de construction
V1 — MVP
1. Modèle de données Pydantic + jeu de test `data/samples/mini.json`
2. Solveur CP-SAT : contraintes dures + vérificateur indépendant
3. Contraintes souples (vœux, pas de trous) + score de qualité détaillé
4. CLI du solveur + benchmark sur un jeu réaliste (cible : moins de 2 min pour 30 enseignants, 20 salles, 15 groupes)
5. API FastAPI + PostgreSQL (Docker Compose)
6. Worker Celery + progression en SSE
7. Frontend : saisie des données, import Excel, affichage de l'EDT (groupe, enseignant, salle)
8. Export PDF et Excel
9. Authentification et rôles
10. Déploiement

V2 — IA et UX : contraintes en langage naturel, diagnostic d'infaisabilité expliqué, génération animée,
glisser-déposer avec détection de conflits, remplacement d'un enseignant absent, FR/AR, PWA.

V3 — Plateforme : multi-établissements, app mobile, tableau de bord, abonnements et paiement en ligne.

## Commandes
```
.\dev.ps1                            # tout lancer (Docker + API + worker + frontend, une fenêtre chacun)
                                     # vérifie Docker, .env, .venv, node_modules, ports 8000/3000 ; applique les migrations
                                     # scripts refusés : powershell -ExecutionPolicy Bypass -File .\dev.ps1
.\dev-stop.ps1                       # tout arrêter (-KeepDocker : garder les conteneurs)

copy .env.example .env               # une fois (racine du dépôt)
docker compose up -d --wait --build  # PostgreSQL (5434) + Redis (6379) + worker d'export (PDF, Excel)

cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,pdf]"             # pdf : extraction de la phase B (pdfplumber)
alembic upgrade head                 # schéma de la base
python -m app.cli create-user --email admin@centre.tn --name "Admin" --superadmin   # premier compte
python -m app.cli create-establishment --name "Centre" --admin admin@centre.tn      # (ou depuis l'UI)
python -m app.cli reset-password --email admin@centre.tn   # set-superadmin, add-member, purge-sessions
uvicorn app.main:app --reload        # API : http://localhost:8000/docs (API_DOCS=false en prod) ; /health
python -m solver.cli ../data/samples/m.json --time-limit 60   # résoudre une instance en ligne de commande
python -m nlp.eval --show wrong      # phrases d'évaluation (data/nlp) : score des règles, cas faux
python -m nlp.eval --provider ollama --model qwen3.5:4b --json out.json   # un modèle : exact, faux, latence
celery -A worker.celery_app worker -Q celery,nlp --pool=solo --loglevel=info   # worker (autre terminal)
# worker en conteneur (optionnel) : docker compose --profile worker up -d --build
pytest                               # tests API ignorés si PostgreSQL / Redis sont arrêtés ; PDF ignorés sous Windows
$env:EDT_FULL_TESTS=1; pytest -m slow   # tests lourds (marqueur slow) sur tous leurs cas, comme la CI de nuit
$env:EDT_TEST_SEED="random"; pytest     # ordre aléatoire, graine affichée (rejouer : EDT_TEST_SEED=<graine>)
                                     # chaque échec : .pytest_cache/failures.jsonl (ordre, tests précédents ; artefact CI)
docker compose --profile test run --rm backend-test   # tests PDF (Pango) dans le conteneur
docker compose up -d --build exporter                  # après un changement dans app/export
ruff format --check .. && ruff check .. && mypy solver app worker tests bench pdf_extract nlp   # ruff : tout le dépôt

cd frontend                          # Node 24+
npm ci
npm run dev                          # http://localhost:3000 (/api -> 127.0.0.1:8000, API_ORIGIN pour changer)
npm run api:schema && npm run api:types   # après un changement de l'API (venv backend actif)
npm run lint && npm run format:check && npm run typecheck && npm test
npm run test:e2e                     # Playwright : API (8001, base edt_optim_e2e), workers Celery (Redis base 14 ; export dans Docker sous Windows), build (3100) ; superadmin e2e créé par la CLI
npm run screenshots                  # captures de docs/screenshots/ (mêmes serveurs que l'e2e, données de test seulement, PNG compressés)
```

## Façon de travailler
- Une étape à la fois ; proposer le plan avant d'écrire beaucoup de code.
- Expliquer les choix de modélisation CP-SAT simplement.
- Une étape est terminée quand : tests verts, ruff et mypy propres, commit fait.
- Petits commits clairs (`feat(solver): ...`, `test(solver): ...`).
- Push sur origin/main à la fin de chaque étape validée.
