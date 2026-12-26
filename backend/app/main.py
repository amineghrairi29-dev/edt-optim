"""FastAPI application.

uvicorn app.main:app --reload        (from backend/, PostgreSQL running)
"""

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.config import Settings, get_settings
from app.errors import install_error_handlers
from app.public.http import install_public_headers, redact_access_log
from app.routers import (
    auth,
    branding,
    dashboard,
    entities,
    establishments,
    excel,
    exports,
    instance,
    members,
    nlp,
    public,
    public_links,
    scenarios,
    solves,
    system,
    terms,
    versions,
)

DESCRIPTION = """
Saisie des données d'un établissement (enseignants, salles, groupes, matières, cours,
grille horaire) et échange au format `Instance` du solveur.

- Toutes les erreurs suivent le format *problem details* (RFC 9457), avec une liste
  `errors` d'éléments `{code, message, entity, id, loc}`.
- Aucun calcul d'emploi du temps ne tourne dans une requête : `POST .../solves` crée un
  job exécuté par le worker Celery ; sa progression se suit en SSE (`.../events`).
- Les exports PDF et Excel sont aussi des jobs (`POST .../solves/{id}/exports`).
- Authentification par session : cookie httpOnly posé par `POST /auth/login`. Toute
  requête qui modifie envoie aussi l'en-tête `X-CSRF-Token` (valeur du cookie CSRF). Un
  établissement dont on n'est pas membre répond 404 ; le rôle lecteur ne fait que
  consulter et exporter (403 `forbidden_role`).
"""

ROUTERS = (
    auth.router,
    establishments.router,
    members.router,
    entities.router,
    instance.router,
    excel.router,
    solves.router,
    terms.router,
    versions.router,
    scenarios.router,
    nlp.router,
    dashboard.router,
    public_links.router,
    branding.router,
    public.router,
    exports.router,
    system.router,
)

# Routes open without a session (a test checks that every other route needs one).
PUBLIC_ROUTES = frozenset(
    {
        ("GET", "/"),
        ("GET", "/health"),
        ("POST", "/auth/login"),
        ("POST", "/auth/signup"),
        ("POST", "/auth/links/inspect"),
        ("POST", "/auth/links/accept"),
        ("GET", "/public/{token}"),
        ("GET", "/public/{token}/groups/{group_id}"),
        ("GET", "/public/{token}/groups/{group_id}/calendar.ics"),
        ("GET", "/public/{token}/branding"),
        ("GET", "/public/{token}/logo"),
    }
)

TAGS = [
    {
        "name": "auth",
        "description": "Connexion, session, liens d'invitation et de réinitialisation.",
    },
    {"name": "establishments", "description": "Établissements (chaque donnée en dépend)."},
    {"name": "members", "description": "Membres, rôles et invitations (admins)."},
    {"name": "settings", "description": "Grille horaire et poids des critères souples."},
    {"name": "teachers", "description": "Enseignants, indisponibilités et créneaux à éviter."},
    {"name": "rooms", "description": "Salles, type et capacité."},
    {"name": "groups", "description": "Groupes d'étudiants."},
    {"name": "subjects", "description": "Matières et type de salle requis."},
    {"name": "lessons", "description": "Besoins horaires : groupe, matière, enseignant."},
    {"name": "instance", "description": "Données complètes : lecture, validation, import, export."},
    {
        "name": "excel",
        "description": "Modèle Excel, export, aperçu d'un import (rien n'est écrit), import "
        "avec les décisions sur les noms de groupes, mémorisées par établissement.",
    },
    {
        "name": "solves",
        "description": "Résolutions : lancement, suivi en SSE, annulation, résultat.",
    },
    {"name": "terms", "description": "Semestres : chaque version d'emploi du temps en dépend."},
    {
        "name": "versions",
        "description": "Versions d'un emploi du temps : brouillon, publication (une par "
        "semestre), modifications manuelles journalisées, changements entre deux versions.",
    },
    {
        "name": "scenarios",
        "description": "Scénarios « et si » d'un semestre : copie figée d'une version et "
        "changements nommés, résolus et comparés à un témoin (même base, même durée) ; "
        "diagnostic quand aucun emploi du temps n'existe.",
    },
    {
        "name": "nlp",
        "description": "Contraintes en langage naturel (français, arabe, darija) : changements "
        "à confirmer un par un et questions, jamais un emploi du temps ; règles d'abord, puis "
        "un modèle de langue en job (local, ou en ligne si l'établissement l'autorise) ; "
        "journal pour les admins.",
    },
    {
        "name": "dashboard",
        "description": "Tableau de bord d'un semestre : indicateurs de la version publiée, "
        "occupation des salles, charge des enseignants, état des scénarios.",
    },
    {
        "name": "public",
        "description": "Pages publiques des étudiants, sans compte : lien à jeton par "
        "établissement (révocable), emploi du temps publié par groupe, abonnement calendrier.",
    },
    {
        "name": "branding",
        "description": "Charte d'un établissement : couleurs (corrigées pour le contraste AA), "
        "polices d'un catalogue fermé, logo PNG.",
    },
    {
        "name": "exports",
        "description": "Export d'un emploi du temps en PDF ou en Excel (job du worker d'export).",
    },
    {"name": "system", "description": "État du service."},
]


def create_app(settings: Settings | None = None) -> FastAPI:
    """``API_DOCS=false`` (production) serves neither /docs, /redoc nor /openapi.json."""
    docs = (settings or get_settings()).api_docs
    app = FastAPI(
        title="EDT-Optim API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    install_error_handlers(app)
    install_public_headers(app)
    for router in ROUTERS:
        app.include_router(router)

    if docs:

        @app.get("/", include_in_schema=False)
        def root() -> RedirectResponse:
            return RedirectResponse("/docs")

    return app


redact_access_log()
app = create_app()
