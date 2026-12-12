"""FastAPI application.

uvicorn app.main:app --reload        (from backend/, PostgreSQL running)
"""

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.errors import install_error_handlers
from app.routers import entities, establishments, excel, exports, instance, solves

DESCRIPTION = """
Saisie des données d'un établissement (enseignants, salles, groupes, matières, cours,
grille horaire) et échange au format `Instance` du solveur.

- Toutes les erreurs suivent le format *problem details* (RFC 9457), avec une liste
  `errors` d'éléments `{code, message, entity, id, loc}`.
- Aucun calcul d'emploi du temps ne tourne dans une requête : `POST .../solves` crée un
  job exécuté par le worker Celery ; sa progression se suit en SSE (`.../events`).
- Les exports PDF et Excel sont aussi des jobs (`POST .../solves/{id}/exports`).
- Pas encore d'authentification (étape 9).
"""

TAGS = [
    {"name": "establishments", "description": "Établissements (chaque donnée en dépend)."},
    {"name": "settings", "description": "Grille horaire et poids des critères souples."},
    {"name": "teachers", "description": "Enseignants, indisponibilités et créneaux à éviter."},
    {"name": "rooms", "description": "Salles, type et capacité."},
    {"name": "groups", "description": "Groupes d'étudiants."},
    {"name": "subjects", "description": "Matières et type de salle requis."},
    {"name": "lessons", "description": "Besoins horaires : groupe, matière, enseignant."},
    {"name": "instance", "description": "Données complètes : lecture, validation, import, export."},
    {
        "name": "excel",
        "description": "Modèle Excel, export et aperçu d'un import (rien n'est écrit).",
    },
    {
        "name": "solves",
        "description": "Résolutions : lancement, suivi en SSE, annulation, résultat.",
    },
    {
        "name": "exports",
        "description": "Export d'un emploi du temps en PDF ou en Excel (job du worker d'export).",
    },
    {"name": "system", "description": "État du service."},
]


def create_app() -> FastAPI:
    app = FastAPI(
        title="EDT-Optim API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
    )
    install_error_handlers(app)
    app.include_router(establishments.router)
    app.include_router(entities.router)
    app.include_router(instance.router)
    app.include_router(excel.router)
    app.include_router(solves.router)
    app.include_router(exports.router)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/docs")

    @app.get("/health", tags=["system"], summary="Liveness check")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
