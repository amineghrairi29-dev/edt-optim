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

## 2026-12-11 — API FastAPI + PostgreSQL (V1, étape 5)

### Dépendances ajoutées
| Paquet | Raison |
|---|---|
| `fastapi` | API HTTP imposée par la stack ; schémas Pydantic v2 natifs et documentation OpenAPI générée. |
| `uvicorn[standard]` | Serveur ASGI pour lancer l'API (développement, puis déploiement). |
| `sqlalchemy` (2.x) | ORM imposé par la stack. Les modèles seront réutilisés par le worker Celery. |
| `alembic` | Migrations du schéma, imposées par la stack. |
| `psycopg[binary]` (3.x) | Pilote PostgreSQL. Wheels Python 3.14 disponibles ; il gère le sync comme l'async. |
| `pydantic-settings` | Configuration par variables d'environnement ou `.env`, validée et typée. |
| `httpx` (dev) | Requis par le `TestClient` de FastAPI. |

Ces paquets sont dans les dépendances principales, car le même paquet sert l'API et le
worker. La règle « `solver/` ne dépend ni de FastAPI ni de la base » est vérifiée par un test
(sous-processus : importer le solveur ne charge ni `fastapi`, ni `sqlalchemy`, ni `psycopg`).

### Retenu
- **Accès base synchrone** (SQLAlchemy 2 + psycopg 3) :
  - Celery est synchrone : le worker de l'étape 6 utilisera les mêmes modèles et la même
    `Session`, sans deuxième moteur.
  - L'API ne calcule rien. FastAPI exécute les routes `def` dans un pool de threads, ce qui
    suffit pour une saisie administrative.
  - Le flux SSE de l'étape 6 lira Redis, pas la base.
  - psycopg 3 sait aussi faire de l'async si un besoin apparaît.
- **Clés composites `(establishment_id, id)`** sur chaque table métier :
  - `id` est l'identifiant métier de l'`Instance` (« T1 »).
  - Les clés étrangères composites empêchent, au niveau de la base, qu'un cours d'un
    établissement référence l'enseignant d'un autre.
  - Elles sont en `ON UPDATE CASCADE` : renommer un id deviendra possible plus tard sans
    migration. En V1, l'API ne permet pas de modifier un id (les schémas Update n'ont pas
    d'`id`).
  - `establishment_id` est présent partout dès maintenant, pour le multi-établissement de la V3.
- **Nommage** : la table des groupes s'appelle `student_group` (`GROUP` est un mot réservé
  SQL) ; l'API garde `/groups`.
- **Ordre conservé** : une colonne `position` garde l'ordre de l'`Instance`, si bien qu'un
  import suivi d'un export redonne le même document.
- **Créneaux** : une ligne par (ressource, jour, créneau). Pour les enseignants, une colonne
  `kind` (`unavailable` ou `avoid`) : un même créneau ne peut pas avoir les deux. L'API
  refuse ce cas avant l'écriture, avec le même code et le même message que l'`Instance`.
- **Pydantic, source de vérité** :
  - Les schémas Create et Read sont les modèles du solveur.
  - Les schémas Update sont partiels ; l'entité fusionnée est revalidée par le modèle du
    solveur.
  - Les règles entre entités restent sur `Instance`, et ne sont pas recopiées :
    - les références sont vérifiées par l'API au moment de l'écriture (message clair) et
      garanties par les clés étrangères ;
    - le reste est signalé par `validate`.
- **Erreurs structurées** : `Instance` expose ses problèmes sous la forme
  `{code, message, entity, id}`, par exemple `slot_outside_grid`, `teacher`, `T1`. Le message
  texte global ne change pas.
- **`validate`** répond 200 `{valid, errors}`. Sans corps, il valide les données enregistrées.
  Avec une `Instance` en corps, il valide ce document sans rien écrire (référence cassée dans
  un fichier avant import).
- **Import** : document validé en entier d'abord. Il est refusé si l'établissement a déjà des
  données, sauf avec `replace=true`. **Export** : même format que `data/samples`, possible même
  sur des données incomplètes (sauvegarde).
- **Format d'erreur unique** : *problem details* (RFC 9457), `application/problem+json`,
  avec une liste `errors` d'éléments `{code, message, entity, id, loc}`.
- **Résolutions** : les tables `solve_run` et `assignment` existent déjà ; elles seront
  remplies par le worker à l'étape 6.
  - `solve_run` garde un instantané de l'`Instance` résolue.
  - `assignment` n'a pas de clé étrangère vers les cours ni vers les salles : il appartient à
    l'instantané.
- **PostgreSQL 18 en conteneur**, publié sur le port **5434** : sur la machine de
  développement, des PostgreSQL locaux occupent déjà 5432 et 5433. Le port se règle par
  `POSTGRES_PORT` dans `.env`.
- **Tests** sur une vraie base (`edt_optim_test`) :
  - le schéma est reconstruit une fois par les migrations (downgrade puis upgrade) ;
  - chaque test tourne dans une transaction annulée à la fin ;
  - sans base disponible, les tests sont ignorés en local, mais échouent en CI
    (`REQUIRE_DB=1`).

### Points ouverts
- Starlette signale que `httpx` est déprécié pour son `TestClient` et recommande `httpx2`. À
  trancher avant d'ajouter cette dépendance.
- Pas de pagination des listes en V1 (quelques centaines de lignes au plus par établissement).
- ~~Pas d'authentification avant l'étape 9~~ : voir l'étape 9.

## 2026-12-12 — Worker Celery et progression en SSE (V1, étape 6)

### Dépendances ajoutées
| Paquet | Raison |
|---|---|
| `celery[redis]` | File de tâches imposée par la stack : le calcul tourne dans un worker, jamais dans une requête HTTP. |
| `redis` | Client Redis (sync pour le worker, `redis.asyncio` pour le flux SSE). Il sert aussi de courtier Celery. |

Redis 8 tourne en conteneur, publié sur `127.0.0.1:6379` seulement (comme PostgreSQL). Si la
licence de Redis 8 pose problème au déploiement, Valkey est une alternative compatible.

### Retenu
- **Pool du worker** :
  - en local sous Windows : `--pool=solo` (prefork n'est pas supporté sous Windows) ;
  - en Docker (profil `worker`) : `--pool=prefork`, concurrence 1 par défaut
    (`WORKER_CONCURRENCY`). CP-SAT utilise déjà plusieurs cœurs (`SOLVER_NUM_WORKERS`).
  - `acks_late`, `prefetch_multiplier=1` : une tâche perdue avec le worker est relivrée.
- **Un seul calcul actif par établissement** : index unique partiel sur `solve_run`
  (`job_status IN ('queued', 'running')`). L'API répond 409 `solve_in_progress` ; une course
  entre deux requêtes est aussi rattrapée (violation d'unicité → 409).
- **Démarrage** : l'`Instance` est validée (422 avec la liste structurée), puis figée dans
  `instance_snapshot`. La tâche ne lit que cet instantané : modifier les données pendant le
  calcul ne le perturbe pas. Si le courtier est injoignable, le run passe `failed` et l'API
  répond 503.
- **Réservation atomique** : le worker passe le run de `queued` à `running` par un seul
  `UPDATE ... RETURNING`. Une tâche relivrée ou un run déjà annulé est ignoré.
- **Annulation** :
  - run `queued` : passé `cancelled` directement par l'API ;
  - run `running` : l'API pose un drapeau Redis ; le worker le surveille et lève un
    `threading.Event` ; le solveur appelle `CpSolver.stop_search()`. Le run finit `cancelled`
    avec la meilleure solution trouvée (vérifiée et enregistrée), ou sans solution.
  - La phase des salles (rapide) n'est pas interrompue ; pas de repli en mode direct après
    une annulation.
- **Vérificateur dans le worker** : chaque résultat passe par `verify` avant d'être écrit.
  Une violation fait échouer le run (`failed`) au lieu d'enregistrer un EDT faux.
- **Deux filets contre un run bloqué en `running`** :
  - un `time_limit` Celery dur, égal à `time_limit_s` du run + `STALE_MARGIN_S` (120 s), passé
    à l'envoi de la tâche. Il tue le processus enfant du pool prefork (Docker).
    **Il ne s'applique pas au pool solo sous Windows** : Celery n'y applique pas de limite dure,
    et seul le reaper protège.
  - le **reaper paresseux** : à chaque démarrage ou lecture de runs, l'API marque `failed` les
    runs `running` dont `started_at + time_limit_s + marge` est dépassé. Il ne touche pas aux
    runs `queued` (un worker arrêté les reprendra).
- **Progression par Redis Streams** (et non pub/sub, qui perd tout message publié sans
  abonné) :
  - `solve:{id}:events` : événements `status`, `progress`, `final` (longueur max 1000, TTL 24 h,
    1 h après la fin) ;
  - `solve:{id}:progress` : dernier `progress`, pour l'état initial d'un nouveau client ;
  - `solve:{id}:cancel` : drapeau d'annulation.
- **SSE** (`GET .../solves/{id}/events`) :
  - chaque événement porte l'id de l'entrée du stream ; une reconnexion avec `Last-Event-ID`
    reprend exactement après le dernier événement reçu ;
  - sans `Last-Event-ID`, l'API lit **d'abord** l'id de la dernière entrée (`XREVRANGE COUNT 1`),
    **puis** l'état en base, puis fait `XREAD` à partir de cet id. Un événement publié entre la
    lecture de la base et le premier `XREAD` n'est donc pas perdu (testé). Au pire, un
    événement est reçu en double, ce que le client tolère (l'état est idempotent) ;
  - envoi : l'état courant, puis la progression, puis un événement `final` qui clôt le flux ;
  - keepalive toutes les 15 s ; à chaque keepalive, la base est relue : si le run est terminé
    sans événement `final` (stream expiré, worker tué), l'API envoie quand même le `final`.
- **Instantanés pour l'animation** : le solveur limite lui-même les instantanés à 2 par seconde
  au plus (`snapshot_interval_s=0.5`). Format compact : tableaux
  `[lesson_id, session_index, day, start_period, room_id]`, avec `room_id` à `null` pendant
  la phase des créneaux.
- **URL en `127.0.0.1`** plutôt que `localhost` : sous Windows, `localhost` essaie d'abord
  `::1`, ce qui coûtait environ 2 s par connexion (les tests SSE passaient de 1,3 s à 28 s).
- **Contraintes CHECK des énumérations** : `alembic check` ne voit pas l'ajout d'une valeur à
  un enum (`cancelled` a manqué dans le CHECK de `reason`). Un test compare désormais chaque
  colonne enum à sa contrainte `ck_{table}_{enum}` en base.
- **Tests** :
  - le runner est testé directement sur PostgreSQL ;
  - les endpoints et le flux SSE sur un vrai Redis (base 15, vidée à chaque test) ;
  - un test de bout en bout lance un vrai worker Celery (pool solo) contre PostgreSQL et Redis ;
  - sans Redis, ces tests sont ignorés en local et échouent en CI (`REQUIRE_REDIS=1`).

### Points ouverts
- Pas de reprise d'un run interrompu : un run tué est `failed`, il faut en relancer un.
- Les streams expirent après 24 h ; l'historique durable est en base (`solve_run`,
  `assignment`).

## 2026-12-12 — Frontend : socle et écrans de saisie (V1, étape 7a)

### Dépendances ajoutées (`frontend/package.json`)
| Paquet | Raison |
|---|---|
| `next` 16, `react` 19 | Imposés par la stack (App Router). |
| `tailwindcss` 4 (+ `@tailwindcss/turbopack`) | Imposé. Les tokens de `docs/design.md` sont des variables CSS (`globals.css`), exposées par `@theme`. |
| `radix-ui`, `class-variance-authority`, `cn`, `lucide-react`, `sonner`, `tw-animate-css` | Dépendances des composants shadcn/ui (copiés dans `src/components/ui`, restylés aux tokens). `cn` remplace `clsx` + `tailwind-merge` dans la version actuelle de shadcn. `shadcn` (dev) fournit la feuille `shadcn/tailwind.css`. |
| `motion` | Framer Motion, sous son nom de paquet actuel (`motion/react`). |
| `next-intl` | i18n imposée : FR par défaut, AR préparé (RTL). |
| `@tanstack/react-query` | Cache des données serveur : chargement, erreurs, invalidation après écriture, état partagé (rapport de `validate`). Évite un état global fait main. |
| `openapi-typescript` (dev) | Génère `src/api/schema.d.ts` depuis l'OpenAPI de FastAPI : une seule source de vérité pour les types (Pydantic). |
| `openapi-fetch` | Client unique (≈ 6 ko) typé par ces types : chemins, paramètres, corps et réponses vérifiés à la compilation, sans générer de code d'exécution. |
| `vitest`, `@vitejs/plugin-react`, `jsdom`, `@testing-library/*` (dev) | Tests des composants. |
| `@playwright/test` (dev) | Test de bout en bout. |
| `prettier`, `prettier-plugin-tailwindcss`, `eslint-config-prettier` (dev) | Format ; ESLint vient de `create-next-app` (`eslint-config-next`, qui embarque jsx-a11y). |

Écartés : `react-hook-form` et `zod`. Pydantic reste la seule source des règles : les
formulaires gardent les attributs HTML (`required`, `min`, `pattern`, `type="time"`) pour une
aide immédiate, et les erreurs 422 / 409 de l'API sont placées sur le bon champ.

### Retenu
- **Pas de `cacheComponents`** (activé par défaut par `create-next-app` 16.5) : la locale est
  lue dans un cookie par le layout racine, donc chaque page est dynamique, et les données sont
  chargées dans le navigateur par TanStack Query. À revoir quand Next.js l'imposera (prochaine
  version majeure).
- **Locale sans préfixe d'URL** : cookie `NEXT_LOCALE` (application d'administration, pas de
  SEO). `<html lang dir>` suit la locale. Les clés absentes de `ar.json` retombent sur le
  français. ESLint (`react/jsx-no-literals`) refuse tout texte en dur dans le JSX.
- **Établissement dans l'URL** : `/` liste et crée les établissements ; `/e/{id}/…` porte
  toutes les pages (liens profonds, et multi-établissements de la V3 sans refonte).
- **Proxy `/api` → FastAPI** par `rewrites` de Next.js : même origine, pas de CORS, et le SSE
  de l'étape 7b passera par le même chemin. Les rewrites sont figées au build (`API_ORIGIN`).
- **Types générés** : `python -m app.export_openapi` écrit `frontend/openapi.json` sans
  serveur ; `npm run api:types` en tire les types. La CI échoue si l'un des deux est en
  retard sur l'API.
- **Erreurs** : un `ErrorItem` va sur le champ nommé par son `loc` ; sans `loc`, son `code`
  décide (`duplicate_id` → identifiant, `unknown_teacher` → enseignant, etc.) ; le reste
  s'affiche en tête du formulaire. Les messages sont traduits par code ; un code inconnu
  garde le message de l'API.
- **« Vérifier »** : le rapport est gardé dans le cache de requêtes. Chaque erreur est un lien
  vers la ligne (`?highlight=id`, défilement, focus, contour) ; les lignes en erreur des
  tableaux sont surlignées en `danger` à 15 %. Les erreurs identiques d'une même entité sont
  regroupées avec un compteur.
- **Mini-grille des créneaux** : vrais boutons, un seul arrêt de tabulation, flèches (inversées
  en RTL). Enseignant : libre → indisponible → à éviter → libre ; salle et groupe : deux états.
  Chaque état a une icône en plus de sa couleur.
- **Couleur des matières** : attribuée par hachage stable (FNV-1a) de l'id parmi les 10
  carreaux. Le choix manuel sera stocké **plus tard en base côté interface, jamais dans
  `Instance`** : le solveur n'en a pas besoin.
- **Cobalt** passe de `#2F6BFF` à `#2F6AFF` : le contraste avec le blanc était de 4,499:1. Un
  test vérifie désormais le contraste de chaque carreau et des textes du thème nuit.
- **États vides et chargement** : créneaux en pointillés `border` et texte `text-muted`, pas de
  spinner.
- **Test de bout en bout** : Playwright démarre sa propre API (port 8001, base
  `edt_optim_e2e`, distincte de celle des tests API qui la vident au démarrage ; migrations
  appliquées) et un build de l'interface (port 3100) : les
  données de développement ne sont jamais touchées.

### Points ouverts
- ~~Sous Windows, Vitest échoue (« failed to find the current suite ») si le terminal est dans
  `c:\…` en minuscule~~ : corrigé, `npm test` passe par `frontend/scripts/vitest.mjs` (le CLI
  chargé depuis `c:/…` et `vitest` résolu en `C:/…` dans les tests faisaient deux runners).
- Le sélecteur de fichier d'import garde le texte natif du navigateur.

## 2026-12-12 — Traduction arabe de l'interface (V1, étape 7a)

### Retenu
- **Arabe standard**, vocabulaire de l'administration scolaire tunisienne. Toutes les clés de
  `fr.json` sont traduites ; un test échoue si une clé manque dans `ar.json` ou si un message
  n'a pas les mêmes arguments ICU (`{id}`, `{count}`…) qu'en français.
- **Chiffres occidentaux (0-9)** : next-intl reçoit la locale `ar-u-nu-latn` (Unicode
  extension « numbering system = latin »), quel que soit l'ICU du navigateur ; un `ar` seul
  donne `١٢` sur certains navigateurs. L'application garde `ar` (cookie, `lang`, `dir`).
  Heures au format `08:30`, telles que saisies dans la grille.
- **Pluriels arabes** : formes `one` (واحد), `two` (المثنّى), `few` (3 à 10, جمع),
  `many` (11 à 99, تمييز منصوب) et `other` (100 et plus) dans les compteurs.
- **Ponctuation** : `؟` et `،` arabes ; les identifiants et noms techniques (JSON, Instance,
  `data/samples`) restent en caractères latins.

### Termes choisis (à relire)

| Français | Arabe | Remarque |
|---|---|---|
| Emploi du temps | جدول الأوقات | |
| Établissement | مؤسسة / المؤسسات | |
| Enseignant | أستاذ / الأساتذة | remplace « المدرّسون » de l'étape 7a |
| Salle | قاعة / القاعات | |
| Groupe | فوج / الأفواج | |
| Matière | مادة / المواد | |
| Cours (matière × groupe × enseignant) | درس / الدروس | à confirmer : « حصص » désigne déjà les séances |
| Séance | حصة / الحصص | « عدد الحصص في الأسبوع » |
| Créneau | فترة / الفترات | distinct de la séance (حصة) |
| Grille horaire | الشبكة الزمنية | |
| Pause | استراحة | |
| Bloc (entre deux pauses) | كتلة | |
| Libre / indisponible / à éviter | متاحة / غير متاحة / يُفضَّل تجنّبها | |
| Disponibilités / indisponibilités | التوفّر / فترات عدم التوفّر | |
| Trous (groupes, enseignants) | ساعات الفراغ | |
| Vœux des enseignants | رغبات الأساتذة | |
| Poids des critères | أوزان المعايير | |
| Solveur | المُحلِّل | |
| Jours travaillés | أيام العمل | |
| Effectif | عدد المتعلّمين | couvre élèves, étudiants et stagiaires |
| Capacité | السعة | |
| Type de salle | نوع القاعة | |
| Identifiant | المعرّف | |
| Durée (créneaux) | المدّة (بالفترات) | |
| Vérifier / vérification | تحقّق / التحقّق | |
| Génération (de l'EDT) | إعداد الجدول | |
| Paramètres | الإعدادات | |
| Import / export | استيراد / تصدير | |
| Enregistrer / Supprimer / Modifier | حفظ / حذف / تعديل | |
| Obligatoire | إجباري | |
| Ligne (d'un tableau) | سطر / أسطر | |
| Lundi … Dimanche | الإثنين، الثلاثاء، الأربعاء، الخميس، الجمعة، السبت، الأحد | |
| Lun … Dim (abrégés) | إثنين، ثلاثاء، أربعاء، خميس، جمعة، سبت، أحد | sans l'article |

### Points ouverts
- « درس » pour *Cours* et « المُحلِّل » pour *Solveur* : à valider avec un établissement.
- Relecture par un locuteur natif du milieu scolaire avant la mise en production.

## 2026-12-12 — Écran Emploi du temps et génération animée (V1, étape 7b)

### Retenu
- **SSE à travers le rewrite Next.js** : testé avant l'écran. `next start` compresse les réponses
  en gzip, y compris `text/event-stream`, et le flux n'arrivait alors au navigateur qu'à sa
  fin (8 événements espacés de 0,5 s, tous reçus d'un bloc à 4 s). Le proxy lui-même ne
  bufferise pas. L'API envoie désormais `Cache-Control: no-cache, no-transform` : le
  middleware de compression de Next.js (comme la plupart des proxys et CDN) ne transforme pas
  ces réponses. Vérifié : événements reçus en temps réel, `Last-Event-ID` transmis, la
  déconnexion du navigateur ferme le flux côté API. On garde la compression pour le reste
  du site (pas de `compress: false`).
- **Pénalités structurées** : chaque `Penalty` garde son `message` et nomme aussi ce qu'elle
  concerne : `teacher_id` / `group_id` / `lesson_id`, `day`, `period` et `sessions`
  (`lesson_id`, `session_index`). Trou : les séances juste avant et juste après ; jour de
  présence : les séances de l'enseignant ce jour-là ; vœu : la séance ; étalement : les
  séances des deux jours. L'interface met ces carreaux en évidence et traduit la pénalité à
  partir de ces champs, pas du message (anglais, destiné aux journaux et à la CLI). Les champs
  ont des valeurs par défaut : les scores déjà enregistrés se relisent sans migration.
- **Instantané d'un run** : `GET .../solves/{id}/instance` renvoie l'`Instance` figée au
  démarrage. L'écran affiche un run avec ses propres données (noms, cours, salles), même si
  elles ont changé depuis.
- **Reprise du flux** : `EventSource` se reconnecte seul avec `Last-Event-ID` après une coupure
  réseau, mais se ferme définitivement sur une réponse HTTP en erreur (API redémarrée derrière
  le proxy : 500). L'interface ouvre alors un nouvel `EventSource`, qui ne peut pas poser
  d'en-tête : l'API accepte le même curseur en paramètre `last_event_id` (l'en-tête reste
  prioritaire).
- **Suivi d'une génération** : un reducer pur (`lib/solve-stream.ts`) applique les événements
  `state`, `status`, `progress` et `final`. Un événement dont l'id n'est pas plus récent que le
  dernier reçu est ignoré ; un `progress` plus ancien que celui de l'état (rejoué après une
  reconnexion sans curseur) aussi, d'après `elapsed_s`. Une coupure réseau est reprise par le
  navigateur ; après une erreur HTTP, la page rouvre un `EventSource` avec `?last_event_id=`,
  après 1, 2, 4 puis 8 s.
- **Run affiché** : celui de l'URL (`?run=`), sinon celui qui est suivi en direct (il reste
  affiché quand il se termine, même annulé ou sans solution), sinon le dernier run réussi.
  « Générer » met le nouveau run dans l'URL.
- **Durées** : Rapide 30 s, Standard 60 s, Approfondi 120 s ; le mode reste `auto` et n'est pas
  exposé. L'interface ne dit jamais « solveur » (un test parcourt les messages FR et AR).
- **Barre de progression** : temps écoulé sur la durée choisie, recalé sur `elapsed_s` à chaque
  solution et avancé localement entre deux événements.
- **Correspondance des carreaux** (`lib/match-sessions.ts`) : les séances d'un cours sont
  interchangeables et le solveur renumérote `session_index` dans l'ordre chronologique après
  chaque solution. Une clé (cours, index) ferait glisser plusieurs carreaux pour un seul
  déplacement. Pour chaque cours : une séance restée sur son créneau garde son carreau ; les
  autres reprennent les carreaux restants, dans l'ordre de la semaine ; une séance en trop
  reçoit un nouveau carreau. Les clés sont calculées sur toutes les séances, puis filtrées par
  vue : un carreau qui quitte une vue (changement de salle) et y revient garde sa clé.
- **Animation** (Motion) : la grille d'une vue est montée une fois par vue
  (`AnimatePresence initial={false}`) ; changer de vue ne rejoue pas les arrivées (fondu de
  200 ms). Un carreau qui entre dans la vue se retourne (`rotateX -85° → 0`, 500 ms), dans
  l'ordre d'arrivée de l'événement, avec 40 à 110 ms d'écart (vague d'environ 1,2 s au plus) ;
  un carreau qui change de créneau glisse (`layout="position"`, 700 ms) avec un contour blanc
  de 3 px ; un carreau qui quitte la vue s'efface en fondu (200 ms). Le badge « Optimal » ne
  s'anime qu'à la fin d'une génération suivie en direct. `prefers-reduced-motion` : ni
  retournement, ni glissement, ni halo.
- **Taille M** : seule la vue choisie est rendue (une trentaine de carreaux, pas 190), les
  instantanés arrivent au plus deux fois par seconde.
- **Test de bout en bout avec un vrai worker** : Playwright démarre l'API (8001), un worker
  Celery (pool solo, sous Windows comme sous Linux) et le build de l'interface (3100). Le
  worker n'a pas d'URL : Playwright attend sa ligne « ready. » (`webServer.wait.stderr`). API
  et worker utilisent la base Redis 14 : un worker de développement (base 0) ne prend jamais
  une tâche de bout en bout. Le scénario génère `mini.json`, vérifie que le flux SSE traverse
  le rewrite sans compression, parcourt les trois vues, le rapport de score et l'historique.
  La CI ajoute un service Redis au job e2e.
- **Vérification dans un vrai navigateur** : captures sur `mini.json` et `m.json` (6 jours). Le
  rapport de score passe sous la grille (à côté seulement en `2xl`) pour que six jours
  tiennent ; les noms des carreaux passent à la ligne au lieu d'être coupés.
- **Horloge d'animation simulée dans les tests** : le retournement des carreaux est vérifié
  image par image (`tile-landing.test.tsx`), avec les faux timers de Vitest sur
  `requestAnimationFrame` et `performance`, comme le `FakeClock` du backend. Motion lit
  `requestAnimationFrame` une seule fois, au chargement de sa boucle d'images : le faux timer
  est donc installé par `vi.hoisted`, avant tout import, dans un fichier à part. `setTimeout`
  reste réel, si bien que `findBy` / `waitFor` fonctionnent. L'assertion d'origine, qui
  dépendait du temps réel, échouait sous charge ; elle est maintenant déterministe.

## 2026-12-12 — Import et export Excel (V1, étape 7c)

### Dépendances ajoutées
| Paquet | Raison |
|---|---|
| `openpyxl` | Lecture et écriture des classeurs `.xlsx` (modèle, export, import). Lecture en `read_only`, formules lues comme valeurs (`data_only`). |
| `defusedxml` | openpyxl l'utilise automatiquement s'il est installé : protège le parseur XML contre les attaques par entités (billion laughs, entités externes) dans un fichier envoyé. |
| `python-multipart` | Requis par Starlette pour lire un envoi `multipart/form-data`. |
| `types-openpyxl` (dev) | Types d'openpyxl pour `mypy --strict`. |

### Retenu
- **Une seule source de règles** : `app/excel/` ne fait que lire les cellules et les normaliser,
  puis construit le dict brut d'une `Instance` en retenant l'origine de chaque valeur (feuille,
  ligne, colonne). La validation reste celle d'`Instance`. Ses erreurs (champ Pydantic ou
  `Issue` de cohérence) sont replacées sur leur cellule. Aucune règle métier n'est recopiée.
- **Erreurs de grille localisables** : `TimeGrid` lève toujours `value_error` avec le même
  message, mais son `ctx` liste aussi chaque problème (jour en double, premier créneau hors
  bloc, chevauchement) : l'import pointe la bonne ligne sans réécrire la règle.
- **Disposition** (`app/excel/layout.py`, partagée par l'écriture et la lecture) :
  - une feuille par entité, plus « Indisponibilités et vœux » (une ligne par créneau ; créneau
    vide = toute la journée ; créneau désigné par son heure de début ou son numéro) et
    « Poids » ;
  - une feuille « Lisez-moi » en tête ;
  - en-têtes en français, avec une note d'aide sur chaque en-tête ;
  - les colonnes sont retrouvées par leur en-tête, sans tenir compte de la casse ni des accents :
    l'ordre peut changer, et une colonne en plus est ignorée ;
  - les feuilles « Indisponibilités et vœux » et « Poids » sont optionnelles.
- **Ligne d'exemple** : ligne 2, en gris, chaque cellule préfixée par « ex. » ; les données
  commencent en ligne 3, dans le modèle comme dans l'export. Le lecteur ignore toute ligne dont
  les cellules remplies commencent toutes par « ex. ». Aucune vraie valeur ne commence ainsi
  (un identifiant ne peut pas contenir de point). Une valeur tapée par-dessus l'exemple est donc
  lue comme une donnée.
  - Comparer avec l'exemple, l'idée initiale, aurait ignoré une vraie grille
    « 08:30 | 10:00 | Oui | Lundi » : cette approche est écartée.
- **Tolérance aux saisies réelles** (`app/excel/values.py`) :
  - jours en français ou en arabe, complets ou abrégés, avec ou sans accents ni signes
    diacritiques (`lundi`, `Lun.`, `MON`, `الاثنين`, `الإثنين`, `اثنين`) ;
  - heures `8h30`, `08:30`, `8:30`, `8h`, cellules heure d'Excel ;
  - Oui/Non (`x`, `1`, `نعم`...) ;
  - entiers `22.0` ou `" 22 "` ;
  - lignes vides ignorées partout.
- **Avertissements, jamais de correction silencieuse** : l'aperçu sépare `errors` (bloquent)
  et `warnings` (ne bloquent pas). Chaque avertissement indique la feuille, la ligne, la
  colonne, la valeur lue (`value`) et la valeur retenue (`fixed`) :
  - une référence corrigée de casse (`t1` → `T1`), seulement si un seul identifiant
    correspond (`t1` et `T1` existent tous deux : rien n'est corrigé, l'erreur reste) ;
  - un type de salle normalisé (`Labo Info` → `labo_info`).
- **Aperçu puis confirmation** : `POST .../excel/preview` lit le fichier et répond 200
  `{valid, counts, errors, warnings, instance}` sans rien écrire. L'import est confirmé par
  le `POST .../import` existant, avec l'`instance` de l'aperçu : un seul chemin d'écriture pour
  JSON et Excel. Il revalide tout et garde le 409 / `replace=true`. Pas d'état côté serveur,
  pas de second envoi du fichier.
- **Sécurité de l'envoi** :
  - taille contrôlée sur `Content-Length` **avant** que le parseur multipart ne lise le
    corps (411 sans longueur, 413 au-delà de 5 Mo) ;
  - extension `.xlsx` et signature ZIP obligatoires ; `xl/workbook.xml` présent ;
    classeur à macros (`vbaProject.bin`) refusé (415) ;
  - anti zip-bomb : au plus 50 Mo décompressés (tailles déclarées, que `zipfile` ne dépasse
    jamais) et 500 éléments ;
  - au plus 2 000 lignes de données par feuille et 30 colonnes ;
  - `load_workbook(read_only=True, data_only=True, keep_links=False)` : une formule n'est
    jamais calculée. Sa dernière valeur enregistrée est lue ; sans valeur enregistrée, la
    cellule est vide.
- **Export sûr** : un texte qui commence par `=`, `+`, `-` ou `@` est écrit comme texte, jamais
  comme formule (sans quoi openpyxl l'enregistrerait comme formule).
- **Listes déroulantes : une aide, pas un contrôle**. Toutes ont
  `showErrorMessage=false` : une valeur tapée à la main est toujours acceptée, même quand la
  liste ne fonctionne pas. Les listes portent sur les jours, Oui/Non, la ressource, la nature
  et le critère, ainsi que sur les identifiants des autres feuilles. L'identifiant de la
  feuille des indisponibilités est une liste dépendante, `INDIRECT($A2)` sur les noms
  `Enseignant` / `Salle` / `Groupe`.
- **Vérifié dans LibreOffice 7.4** (headless, conteneur Debian, LibreOffice n'étant pas
  installé sur la machine) :
  - le modèle et un modèle rempli s'ouvrent sans erreur et se convertissent en `.xlsx` et en
    `.ods` ;
  - les 12 listes, dont `INDIRECT`, et les noms définis sont conservés, toujours sans
    message d'erreur ;
  - le fichier rempli puis réenregistré par LibreOffice se relit à l'identique. Il est gardé
    comme fixture de test (`backend/tests/fixtures/filled-by-libreoffice.xlsx`).
- **Interface** (Paramètres → Import Excel) :
  - téléchargements par simples liens ;
  - zone de dépôt ; le bouton « Choisir un fichier » est le chemin accessible ;
  - extension et taille vérifiées aussi côté navigateur, pour une réponse immédiate ;
  - aperçu : comptes, puis erreurs et avertissements dans des tableaux
    Feuille / Ligne / Colonne / Problème ;
  - « Importer » n'est actif que sans erreur. La confirmation de remplacement est partagée
    avec l'import JSON.
- **Modèle en français seulement (V1)** ; jours acceptés en français ou en arabe.
- **Test de bout en bout** : Playwright télécharge le modèle. Un script Python
  (`frontend/e2e/helpers/fill-template.py`, openpyxl du venv backend) le remplit comme le ferait
  un utilisateur. Le premier fichier contient une erreur, localisée à l'écran. Le second est
  importé, puis ses données sont vérifiées dans les écrans.

### Points ouverts
- **Google Sheets** : non vérifié. Une validation de données qui utilise `INDIRECT` y est
  probablement ignorée. La saisie à la main reste acceptée et le serveur contrôle tout.
- **LibreOffice réduit les plages des listes** à environ 1 000 lignes quand il réenregistre en
  `.xlsx` : au-delà, plus de liste déroulante, mais la saisie et l'import restent corrects.
- ~~Un identifiant purement numérique saisi avec des zéros en tête (`007`) devient `7`~~ :
  corrigé après l'étape 7c, voir ci-dessous.
- Modèle en arabe (en-têtes et noms de feuilles) : plus tard.
- Derrière un proxy en production, limiter aussi la taille des requêtes au niveau du proxy
  (`client_max_body_size`).

### Correctif : identifiants au format Texte
- Les colonnes d'identifiants (`Identifiant` de chaque feuille, `Groupe` / `Matière` /
  `Enseignant` de « Cours ») ont le format Texte (`@`), comme style par défaut de la colonne
  et sur chaque cellule exportée : `007` tapé dans le modèle reste `007`.
- Vérifié dans LibreOffice 7.4 par une vraie saisie (`.uno:EnterString`, qui passe par le
  même traitement que le clavier) : `007` reste `'007'` dans « Identifiant » et devient `7`
  dans « Nom » (format Standard). `setFormula` de l'API UNO ignore le format : il ne sert pas
  de test.
- Un identifiant lu dans une cellule nombre (format changé, données collées) donne un
  avertissement `excel_id_number` sur sa cellule : le zéro en tête a déjà été perdu par le
  tableur, le lecteur ne peut pas le retrouver. L'identifiant est gardé tel quel (`7`).

## 2026-12-12 — Export de l'emploi du temps : PDF et Excel (V1, étape 8)

### Dépendances ajoutées
| Paquet | Raison |
|---|---|
| `weasyprint` | PDF à partir de HTML + CSS : mise en page A4, polices embarquées, arabe mis en forme par Pango et HarfBuzz. |
| `jinja2` | Gabarit HTML du PDF, avec `autoescape` : un nom d'établissement ou de groupe ne peut pas injecter de HTML. |
| `pypdf` (dev) | Relire les PDF dans les tests : nombre de pages, texte extrait, polices. |

### Retenu
- **WeasyPrint et Windows, testé en premier** : `pip install weasyprint` passe sous Windows, mais
  `import weasyprint` échoue (Pango et GObject absents). Sous Linux (`python:3.14-slim` +
  `libpango`), un PDF A4 se génère en 0,2 s, l'arabe est correctement lié et RTL.
  - **Tous les exports passent par un job du conteneur `exporter`**, même sous Windows, et même
    pour un seul PDF : l'API ne peut pas imprimer sous Windows, et la règle 3 reste sans
    exception. Installer Pango sous Windows (MSYS2) a été écarté : fragile, propre à chaque poste.
  - L'image du backend installe Pango ; une cible `dev` ajoute les dépendances de test et
    `poppler-utils`. `docker compose --profile test run --rm backend-test` lance les tests PDF
    avec le code monté.
  - WeasyPrint n'est importé qu'au moment d'imprimer : l'API et les tests sans PDF tournent
    sous Windows.
- **File Celery `export`** (`task_routes`), séparée des résolutions (file `celery`) : un export
  n'attend jamais derrière une génération de deux minutes. Le worker de résolution sous Windows
  (solo) n'écoute que `celery` ; le conteneur `exporter` n'écoute que `export`
  (`QUEUES`, concurrence 2) ; en production, un même worker Linux peut prendre les deux.
- **Le worker d'export ne lit pas la base** : l'API lui envoie tout le document (`ExportInput` :
  nom de l'établissement, instantané de l'`Instance`, affectations, score, date). Le conteneur
  n'a besoin que de Redis.
- **Jobs dans Redis seulement** : `export:{id}` (statut JSON) et `export:{id}:file` (octets),
  expirés après 15 min. Le fichier se télécharge tout de suite ; l'emploi du temps reste en
  base et peut être réexporté. Pas de table, pas de migration.
- **API** :
  - `POST .../solves/{id}/exports` `{format, view, ids | null, locale}` → 202 ;
  - `GET .../exports/{id}` (statut) ; `GET .../exports/{id}/file` (pièce jointe) ;
  - 409 `no_timetable` si le run n'a pas d'affectations ; 422 `unknown_export_id` ; 409
    `export_not_ready` ; 503 si le courtier est injoignable (le job passe `failed`).
  - Noms de fichiers ASCII (`edt-groupe-G1.pdf`, `edt-enseignants-ar.xlsx`) : les ids le sont.
- **Suivi côté navigateur par polling** (0,4 s, abandon après 90 s : « le service d'export ne
  répond pas ») : un export dure de 0,3 à 5 s, un flux SSE n'apporterait rien.
- **Contenu** (`app/export/model.py`, pur, testé partout) : une page par groupe, enseignant ou
  salle ; lignes de créneaux et bandeaux de pause ; carreau sur ses créneaux (rowspan) ;
  légende des matières de la page. Le carreau montre ce que la vue ne montre pas (comme à
  l'écran). Date du run en heure de Tunis (UTC+1 fixe : pas de base de fuseaux sous Windows).
- **PDF** : A4 paysage, thème jour, logo 2×2, score et pastille « Optimal », numéro de page.
  La hauteur des lignes est calculée pour que grille, en-tête et légende tiennent sur une page
  (vérifié sur `m.json`, 6 jours × 4 créneaux, et par un test). 15 pages : 3 à 4,5 s.
- **Couleurs** : même palette et même hachage (FNV-1a sur UTF-16) que `tiles.ts`, vérifiés par
  un test qui lit les fichiers du frontend. Encre ≥ 4,5:1 sur chaque carreau ; contour ≥ 3:1 sur
  le papier : un carreau clair (sable, ciel, ardoise…) reçoit un contour de sa couleur assombrie.
- **Polices et texte extrait** : Reem Kufi et Noto Kufi Arabic décomposent une lettre arabe en
  squelette + points partagés ; le texte extrait du PDF était faux (`قاعة` → `تاعت`). Retenu :
  Kufam (titres) et Cairo (texte) pour l'arabe, aussi dans l'interface web (voir design.md).
  Polices embarquées, réduites à une écriture (fonttools, commandes dans
  `app/export/fonts/README.md`). Les polices arabes gardent l'espace et la ponctuation : sans
  eux, une espace dans un texte arabe s'imprimait comme un glyphe manquant.
- **Bidi** : noms dans `<bdi>` ; la date est isolée (LRI…PDI), sinon l'arabe affichait l'heure
  avant la date. WeasyPrint ignore `font-weight: 400 900` dans `@font-face` : les polices
  variables sont déclarées sans plage, le gras fonctionne.
- **Excel** : une feuille par entité (nom nettoyé, 31 caractères, unique), même grille, cellules
  fusionnées pour les séances doubles, couleurs des matières, légende, A4 paysage ajusté à une
  page, pied de page, feuille de droite à gauche en arabe. Vérifié dans LibreOffice (conversion
  PDF : une page par feuille).
- **Interface** : sous la grille, « Exporter » : « Cette vue » (PDF, Excel) et « Tous les
  groupes / enseignants / salles » (PDF, Excel), dans la langue de l'interface.
- **Tests** : modèle, couleurs, Excel relu et HTML échappé sous Windows ; vrais PDF (marqueur
  `pdf` : pages, texte FR et AR extrait, polices) dans le conteneur et en CI (`REQUIRE_PDF=1`) ;
  endpoints sur Redis et PostgreSQL ; Playwright télécharge un PDF, un classeur, puis un PDF en
  arabe. Le worker d'export de bout en bout tourne dans le conteneur sous Windows (base Redis
  14, retiré à la fin), sur la machine en CI.
- **Vitest** : toutes les suites échouaient (« failed to find the current suite »). La cause
  n'était pas l'objet exporté nommé `exports` (renommé `exportJobs`, ce nom marche aussi) ni
  le cache `node_modules/.vite`, mais un terminal ouvert dans `c:\…` (lettre minuscule) :
  deux copies de Vitest chargées. Corrigé par `frontend/scripts/vitest.mjs` (voir l'étape 7a,
  points ouverts).

### Points ouverts
- Après une modification de `backend/app/export`, reconstruire le conteneur :
  `docker compose up -d --build exporter`.
- ~~Deux matières peuvent avoir la même couleur (hachage seul)~~ : corrigé, voir ci-dessous.
- Très grandes grilles (plus de 10 créneaux par jour) : les lignes descendent à 6 mm et le texte
  à 7,5 pt ; au-delà, un nom long est coupé.
- Logo de l'établissement (image envoyée) : pas en V1, le logo EDT-Optim est utilisé.

## 2026-12-12 — Couleurs des matières sans collision (V1, après l'étape 8)

### Retenu
- **Avant** : la couleur d'une matière venait du seul hachage de son id ; avec 10 couleurs, deux
  matières d'un petit établissement partageaient souvent la même (`m.json` : 16 matières sur
  8 couleurs seulement, quatre d'entre elles portées par 3 matières chacune).
- **Attribution par établissement** (`assign_tiles` / `assignTiles`) :
  - matières triées par id, en unités UTF-16 (ordre du `sort()` par défaut de JavaScript ;
    Python trie sur l'encodage UTF-16 BE, qui donne le même ordre) ;
  - la n-ième des dix premières reçoit la n-ième couleur : jusqu'à dix matières, aucune
    collision ;
  - au-delà, le hachage FNV-1a de l'id (les couleurs se répètent forcément).
- **Une seule règle, deux implémentations vérifiées ensemble** : `data/tile-vectors.json` contient
  des vecteurs (mini.json, ordre et doublons, dix matières, ordre des unités UTF-16, plus de
  dix) lus par `backend/tests/test_export.py` et `frontend/src/lib/tiles.test.ts`.
- **Quel ensemble de matières** : à l'écran Emploi du temps et dans les exports, les matières
  de l'instantané du run (le PDF et l'écran d'un même run ont donc toujours les mêmes
  couleurs) ; dans les écrans de saisie, les matières actuelles de l'établissement. Ajouter
  ou renommer une matière peut décaler les couleurs des suivantes dans l'ordre : c'est le prix
  de l'absence de collision sans couleur stockée. Le choix manuel (couleur enregistrée)
  viendra plus tard. → Remplacé le 2026-12-19 par des couleurs enregistrées (ci-dessous).

## 2026-12-19 — Couleurs des matières enregistrées et stables (V1, après l'étape 8)

### Problème
L'attribution du 2026-12-12 était recalculée à chaque affichage (tri des ids) : ajouter une
matière pouvait changer la couleur d'autres matières, et l'écran ne correspondait plus aux emplois
du temps déjà imprimés.

### Retenu
- **Table `subject_colour`** `(establishment_id, subject_id, colour)`, côté interface : la
  couleur n'entre jamais dans l'`Instance` (le solveur ne la voit pas, `GET .../instance` et
  l'export JSON non plus). `colour` : un des dix noms de la palette (CHECK, comme les autres
  énumérations).
- **Pas de clé étrangère vers `subject`** (seulement vers l'établissement, en cascade) : la
  couleur survit à la matière. Un run passé qui montre une matière supprimée garde sa couleur,
  et un import `replace=true` (qui vide puis réécrit les matières) retrouve celles des matières
  qu'il ramène. Même choix que `assignment`, qui ne pointe pas non plus vers les données vivantes.
- **Règle** (`complete_colours` / `completeColours`, une couleur pour chaque matière sans couleur
  enregistrée, dans l'ordre donné) : la première couleur de la palette qu'aucune des matières
  données n'utilise ; quand les dix sont prises, la moins utilisée (la première à égalité). Les
  couleurs enregistrées de matières absentes de la liste (supprimées) ne comptent pas.
- **Quand une couleur est donnée** (`app/colours.py`, `give_colours`) :
  - création d'une matière (`POST .../subjects`) ;
  - import JSON ou Excel (`POST .../import`, le même chemin pour les deux) : les matières déjà
    présentes avant l'import gardent la leur, les nouvelles prennent les couleurs libres dans
    l'ordre du document ;
  - un id supprimé puis recréé est une nouvelle matière : nouvelle couleur.
  Rien d'autre ne réécrit une couleur : ni la modification d'une matière, ni celle d'une autre.
- **Choix manuel** : `PUT .../subjects/{id}/colour` (`{"colour": "saffron"}`), n'importe laquelle
  des dix, même déjà utilisée (l'écran l'indique). `GET .../subject-colours` renvoie toutes les
  couleurs enregistrées, matières supprimées comprises (pour les runs passés).
- **Lecture** : l'écran Emploi du temps et les écrans de saisie lisent `subject-colours` ;
  l'API joint les couleurs à la tâche d'export (`ExportInput.colours`), le worker ne lit toujours
  pas la base. Une matière sans couleur enregistrée (cas qui ne se produit plus par l'API) est
  complétée par la même règle, à l'écran comme dans le PDF.
- **Migration** (`c3e91f04b2d7`) : chaque matière existante reçoit la couleur qu'elle avait avec
  l'ancienne attribution (tri par id, hachage FNV-1a au-delà de dix). L'algorithme est copié et
  figé dans la migration, vérifié sur les anciens vecteurs (section `legacy` de
  `data/tile-vectors.json`, `backend/tests/test_colour_migration.py`) : rien de ce qui a été
  imprimé avant ne change de couleur.

### Écarté
- **Couleur dans `Subject` / l'`Instance`** : c'est une donnée d'affichage ; le solveur et les
  fichiers d'échange n'ont pas à la porter.
- **Instantané des couleurs dans chaque run** : un choix manuel ne s'appliquerait pas aux runs
  déjà calculés, alors que l'utilisateur s'attend à voir sa couleur partout. Les couleurs ne
  changent plus que par l'utilisateur, l'instantané n'apporte donc rien.
- **Couleurs dans le classeur d'import Excel** : l'import ne touche pas aux couleurs ; elles se
  choisissent dans l'écran Matières.

### Points ouverts
- Un id de matière réutilisé après suppression change la couleur de cette matière dans les runs
  passés qui montraient l'ancienne (même id, nouvelle couleur).
- Les lignes de matières supprimées restent en base (quelques octets par matière) ; un nettoyage
  des lignes qu'aucun run ne référence pourra venir avec la suppression des anciens runs.

## 2026-12-19 — Authentification et rôles (V1, étape 9)

### Dépendance ajoutée
| Paquet | Raison |
|---|---|
| `argon2-cffi` | Hachage des mots de passe en Argon2id (paramètres RFC 9106, profil mémoire réduite : t=3, m=64 Mio, p=4), avec `check_needs_rehash` pour relever les paramètres plus tard. Wheels Python 3.14 (abi3). |

Côté frontend, aucune : `proxy.ts` (Next.js 16), `openapi-fetch` (middleware) et `DropdownMenu` de
`radix-ui` (déjà là) suffisent.

### Retenu
- **Session côté serveur, cookie httpOnly** (pas de jeton en en-tête) : un `EventSource` ne peut pas
  poser d'en-tête `Authorization`, et le navigateur parle à l'API sur la même origine (rewrite
  `/api`).
  - Cookie `__Host-edt_session` : `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`, sans `Domain`
    (le préfixe `__Host-` l'impose ; un sous-domaine voisin ne peut ni le poser ni l'écraser).
  - Table `user_session` : seul le **sha256** du jeton est stocké (une fuite de la table ne
    permet pas de rejouer une session). Révocable par suppression de la ligne.
  - **Expiration glissante** de 7 jours d'inactivité, **plafond absolu** de 30 jours.
    `last_seen_at` n'est réécrit qu'une fois par minute au plus.
  - Sessions en PostgreSQL plutôt que dans Redis : durables, jointes à l'utilisateur, révoquées
    par une simple requête (changement ou réinitialisation de mot de passe). Redis sert à la
    limitation de connexion.
  - Les cookies `Secure` passent sur `http://localhost` et `http://127.0.0.1` (Chrome, Firefox) :
    développement et Playwright tournent en HTTP sans réglage. `COOKIE_SECURE=false` (noms sans
    `__Host-`) reste possible pour un hôte HTTP qui n'est pas local.
- **CSRF**, sur toute requête qui modifie (`POST`, `PUT`, `PATCH`, `DELETE`) :
  1. `Sec-Fetch-Site` doit valoir `same-origin` (ou `none`) ; sans cet en-tête (vieux
     navigateur), un `Origin` présent doit être dans `TRUSTED_ORIGINS`. Un client qui n'envoie
     ni l'un ni l'autre (curl, scripts) n'est pas un navigateur : il ne peut pas profiter des
     cookies d'un autre site.
  2. *Synchronizer token* : un jeton propre à la session, posé dans le cookie lisible
     `__Host-edt_csrf`, que l'interface renvoie dans `X-CSRF-Token`
     (`secrets.compare_digest`). Le jeton d'une autre session est refusé.
  - La règle 1 s'applique aussi aux routes publiques (`/auth/login`, liens) : pas de *login CSRF*.
  - Réponse : 403 `csrf_failed`.
- **Connexion** :
  - même réponse (401 `invalid_credentials`) que l'email existe ou non ; pour un email inconnu,
    un hachage factice est quand même vérifié (temps de réponse comparable) ;
  - **limitation** dans Redis (fenêtres fixes de 15 min) : 5 échecs par (email, IP) et 30 par IP,
    puis 429 `too_many_attempts` avec `Retry-After`. Un succès remet le compteur (email, IP) à
    zéro. L'email est haché dans la clé Redis. Un email inconnu est limité de la même façon ;
  - sans Redis, la connexion répond 503 (*fail closed*) : sans compteur, rien n'arrêterait une
    attaque par dictionnaire ;
  - mots de passe : 10 à 128 caractères, différents de l'email, sans règle de composition
    (NIST SP 800-63B).
- **Modèle** : `app_user` (email normalisé en minuscules, unique ; `is_superadmin`), `membership`
  `(user_id, establishment_id, role)` avec `role` ∈ `admin | reader`, `auth_token` (liens),
  `solve_run.created_by` (`ON DELETE SET NULL`, exposé en `started_by` : le nom).
- **Accès aux routes** (`app/routers/deps.py`) :
  - pas de session : 401 `not_authenticated` partout sauf `/health`, `/auth/login`,
    `/auth/signup`, `/auth/links/*` (liste `PUBLIC_ROUTES`) ;
  - pas membre de l'établissement : **404 identique** à celui d'un établissement inexistant ;
  - `EstablishmentDep` décide **par la méthode** : lecture pour tout membre, écriture pour les
    admins (403 `forbidden_role`). Une nouvelle route est donc réservée aux admins par défaut.
    Exceptions explicites : démarrer un export (`MemberEstablishmentDep`, le lecteur exporte),
    membres et invitations (`AdminEstablishmentDep`, même en lecture) ;
  - le **flux SSE** vérifie session et appartenance à l'ouverture, puis à chaque keepalive
    (15 s) : un membre retiré ou une session révoquée ferme le flux ; le navigateur se reconnecte
    et reçoit le 401 ou le 404. Il n'utilise pas `EstablishmentDep`, qui garderait une session de
    base ouverte pendant tout le flux ;
  - exports, téléchargements et modèle Excel sont protégés comme le reste ;
  - `/docs` et `/openapi.json` restent publics (le schéma n'est pas un secret, il est aussi dans
    le bundle) ; à couper en production si besoin (étape 10).
- **Superadmin** : un établissement est un client ; seul un utilisateur `is_superadmin` en crée un
  (403 `superadmin_required` sinon), et en devient le premier admin. Le droit n'est donné ou
  retiré que par la CLI (`set-superadmin`). Il ne donne aucun accès aux établissements dont on
  n'est pas membre.
- **Pas d'inscription publique** (`ALLOW_SIGNUP=false` : `POST /auth/signup` répond 404). Le
  premier compte se crée par la CLI (`python -m app.cli create-user ... --superadmin`) ; le mot de
  passe est demandé deux fois sans écho, ou lu sur l'entrée standard (`--password-stdin`), jamais
  en argument (historique du shell, liste des processus).
- **Liens à usage unique** (pas de service d'email en V1) : invitation (7 jours, email + rôle) et
  réinitialisation du mot de passe par un admin (24 h).
  - Le lien n'est montré qu'une fois à l'admin, qui le transmet lui-même ; seul son sha256 est
    stocké. Une nouvelle invitation pour le même email révoque la précédente.
  - Le jeton est dans le **fragment** (`/invite#jeton`) : jamais envoyé à un serveur, donc absent
    des journaux et du `Referer` ; la page l'efface ensuite de la barre d'adresse, et l'envoie à
    l'API dans le corps d'un `POST` (`/auth/links/inspect`, `/auth/links/accept`).
  - Consommation atomique (`UPDATE ... WHERE used_at IS NULL ... RETURNING`) ; lien expiré,
    utilisé ou révoqué : 410 `link_invalid`. Un refus (mot de passe trop court) ne consomme pas
    le lien.
  - Invitation pour un compte existant : il faut être connecté avec ce compte (409
    `sign_in_required`) ; le compte rejoint l'établissement sans changer de mot de passe.
  - **Réinitialisation par un admin, restreinte** : seulement si *toutes* les appartenances du
    membre sont dans des établissements que l'admin administre, et jamais pour un superadmin
    (403 `reset_not_allowed`). Sans cette règle, l'admin d'un établissement pourrait prendre le
    compte d'une personne qui a accès à d'autres clients. Vérifié à la création du lien et à
    nouveau à son utilisation. La réinitialisation déconnecte toutes les sessions du compte.
- **Au moins un admin par établissement** : rétrograder ou retirer le dernier est refusé (409
  `last_admin`) ; les lignes des admins sont verrouillées (`FOR UPDATE`), si bien que deux admins
  qui se rétrogradent l'un l'autre en même temps ne peuvent pas passer tous les deux.
- **Interface** :
  - `proxy.ts` (le `middleware` renommé de Next.js 16) envoie vers `/login?next=…` une page
    demandée sans cookie de session ; il ne vérifie que la présence du cookie, l'API vérifie la
    session. Une page dont la session expire est renvoyée vers `/login` par son premier 401
    (middleware `openapi-fetch`) ; le flux SSE, qui ne voit pas le statut, demande `/auth/me`
    avant de se reconnecter ;
  - `next` n'accepte qu'un chemin local (`/…`, ni `//`, ni `/\`) : pas de redirection ouverte ;
  - l'interface suit le rôle (`useCanEdit`) : un lecteur ne voit ni création, ni modification,
    ni suppression, ni choix de couleur, ni import, ni Générer / Annuler, ni Paramètres, ni
    Membres ; il consulte et exporte. L'API refuse de toute façon ;
  - page de connexion Zellige : une semaine déjà posée (carreaux, créneaux libres en pointillés,
    bandeau de pause), statique : les animations du produit montrent le solveur, elles ne
    décorent pas.
- **Tests** :
  - matrice d'accès construite depuis la table des routes (`tests/api/test_access.py`) : anonyme
    → 401 partout, non-membre → le 404 exact d'un établissement inexistant, lecteur → 403 sur
    toute écriture sauf l'export et sur les écrans d'admin, lecteur → lecture partout ailleurs
    (SSE et exports compris). Un test échoue si une route n'a pas de dépendance d'accès.
    FastAPI 0.167 range les routeurs inclus dans un objet privé (`app.routes` ne liste plus leurs
    routes) : la matrice parcourt `app.main.ROUTERS` et vérifie qu'elle voit toutes les routes de
    l'OpenAPI ;
  - CSRF, limitation (par compte, par IP, remise à zéro, Redis absent), expiration glissante et
    absolue, révocation, liens (usage unique, expiré, révoqué, remplacé, compte existant),
    dernier admin, restriction de réinitialisation, CLI ;
  - Argon2 allégé dans les tests (`ARGON2_*` : t=1, m=8 Kio, p=1) ;
  - Playwright : un projet `setup` crée le superadmin par la CLI (comme une vraie installation),
    se connecte et garde la session pour les autres scénarios ; `auth.spec.ts` : redirection vers
    la connexion, erreur, retour à la page demandée, déconnexion ; invitation d'un lecteur dans un
    second navigateur, lecteur sans Générer ni écrans d'admin, API qui répond 403
    `forbidden_role` (et `csrf_failed` sans en-tête), lien réutilisé refusé.

### Pour l'étape 10 (déploiement)
- **IP derrière les proxys** : la limitation par IP lit `request.client.host`. Derrière un ou
  plusieurs proxys, ce n'est la vraie IP que si uvicorn fait confiance à la chaîne de proxys
  (`--forwarded-allow-ips` = l'adresse du proxy, `X-Forwarded-For` réécrit par lui). Mal
  configurée, **tous les utilisateurs partagent l'IP du proxy et se bloquent entre eux** (30
  échecs cumulés suffisent) ; trop permissive, un client choisit son IP en forgeant
  `X-Forwarded-For` et contourne la limite. À configurer et à **tester au déploiement** (deux
  clients d'IP différentes ont des compteurs séparés ; un `X-Forwarded-For` forgé est ignoré).
  En local, le rewrite de Next.js et uvicorn sont sur 127.0.0.1, déjà de confiance par défaut.
- Ajouter l'origine de production à `TRUSTED_ORIGINS` (navigateurs sans `Sec-Fetch-Site`).
- HTTPS obligatoire (cookies `Secure`) ; `COOKIE_SECURE` reste `true`.
- `python -m app.cli purge-sessions` périodique (sessions expirées), ou tâche Celery beat.

### Points ouverts
- Pas de changement de mot de passe dans l'interface (l'API `POST /auth/password` existe) ni de
  liste des sessions ouvertes : plus tard.
- Pas de désactivation d'un compte : retirer ses appartenances suffit en V1.
- Les commits intermédiaires de l'étape ne sont pas tous verts isolément (modèle, dépendances et
  fixtures de test partagés) ; l'état final l'est.

## 2026-12-19 — Flux SSE : timeout de lecture Redis

- redis-py 8 lit avec un `socket_timeout` de 5 s par défaut (avant : aucun). Le flux SSE
  bloque sur `XREAD` pendant `KEEPALIVE_S` (15 s) : sans événement pendant 5 s, la lecture
  levait `TimeoutError` et coupait le flux au lieu d'envoyer un keepalive.
- Le client Redis du flux (`stream_client`) a désormais un timeout de lecture de
  `KEEPALIVE_S + 10 s`. Les autres clients Redis ne font aucun appel bloquant et gardent le
  défaut.
- Les tests ne l'avaient pas vu : ils réduisaient `KEEPALIVE_S` à 0,2 s. Un test garde
  maintenant un flux muet pendant 6 s (plus que le défaut de redis-py).
- Un run qui reste « en file d'attente » sans erreur veut dire qu'aucun worker n'écoute la
  queue `celery` : le conteneur `exporter` n'écoute que `export`. Un test vérifie le routage
  des deux tâches et les `QUEUES` du compose.

## 2026-12-19 — Avant le déploiement : moteur absent, santé, scripts de dev, mot de passe, /docs

Aucune dépendance ajoutée.

### « Aucun moteur de calcul actif »
- **Battement de cœur des workers dans Redis**, plutôt que `celery inspect ping` :
  - chaque worker écrit `worker:{queue}:{hostname}`, avec un TTL de 30 s, toutes les 10 s,
    depuis un thread (signaux Celery `worker_ready` et `worker_shutdown`), et inscrit son nom
    dans `workers:{queue}` ;
  - un worker tué sans prévenir disparaît quand sa clé expire. C'est l'horloge de Redis qui
    décide, pas celle de la machine (l'horloge de Docker Desktop peut dériver de celle de
    Windows) ;
  - `inspect ping` aurait répondu faux pendant un calcul : avec le pool solo (Windows), le
    worker ne lit plus ses messages de contrôle tant qu'il calcule. Chaque ping est en plus
    une diffusion qui attend les réponses (de l'ordre d'une seconde) ;
  - le thread bat aussi pendant un calcul : CP-SAT libère le GIL (mesuré : 22 battements
    pendant un calcul de 11 s, intervalle prévu 0,5 s, écart maximum 0,6 s).
- L'API lit la présence avec un **cache de 5 s par queue** (`PresenceCache`) : au plus une
  lecture Redis toutes les 5 s, quel que soit le nombre de flux ouverts.
- Flux SSE : l'événement `state` porte `solve_worker`. Tant que le run est en file, chaque
  keepalive (15 s) refait le contrôle et envoie un événement `worker` quand la réponse change.
  L'interface affiche « Aucun moteur de calcul actif » au lieu de « En attente d'un poste de
  calcul libre… », puis revient à l'attente dès qu'un worker apparaît. Un événement `status`
  (le run démarre) vaut présence.
- **`GET /health`** (public) : `database`, `redis`, `solve_worker`, `export_worker`.
  - `ok` : tout répond.
  - `degraded` (200) : un worker manque. L'API sert, mais calculs ou exports attendent. Un
    200 évite qu'un superviseur redémarre l'API pour un worker absent.
  - `down` (503) : la base ou Redis ne répond pas.
  - Le superviseur de production doit alerter sur `status != "ok"`, et pas seulement sur le
    code HTTP.

### Scripts de développement (Windows)
- `dev.ps1` vérifie, avec un message clair pour chaque cas :
  - que Docker Desktop tourne ;
  - que `.env`, le venv et `node_modules` existent ;
  - que les ports 8000 et 3000 sont libres ;
  - que `dev.ps1` n'est pas déjà lancé.
- Il lance ensuite `docker compose up -d --wait`, puis ouvre trois fenêtres PowerShell
  titrées :
  - l'API (migrations, puis uvicorn) ;
  - le worker de calcul (pool solo, sans `-Q`) ;
  - le frontend.
- Python est appelé directement depuis le venv (`.venv\Scripts\python.exe`), sans
  `Activate.ps1` : la politique d'exécution de Windows bloque souvent ce dernier.
- Les PID des fenêtres vont dans `.dev\pids.json` (ignoré par git). `dev-stop.ps1` ne ferme
  que ces fenêtres, avec leurs processus enfants (`taskkill /T` : le reloader d'uvicorn et
  Node en ont), puis lance `docker compose stop` (les données restent). Un uvicorn lancé à la
  main n'est pas touché.
- Les scripts sont en UTF-8 avec BOM : sans BOM, Windows PowerShell 5.1 lit le fichier dans
  la page de code ANSI et casse les accents.
- Testés par pytest avec `powershell` ou `pwsh` (présent sur les runners Linux de GitHub) :
  analyse syntaxique, plan `-DryRun`, message quand Docker ne répond pas, et, sous Windows
  seulement, fermeture réelle d'un arbre de processus.

### Changer mon mot de passe
- L'écran `/account/password` s'ouvre depuis le menu utilisateur. Il demande le mot de passe
  actuel, puis le nouveau deux fois (la comparaison se fait côté navigateur).
- Il utilise l'API `POST /auth/password` existante : la session courante reste ouverte, les
  autres sont fermées.
- Testé : Vitest (erreurs sous le bon champ, formulaire vidé) et Playwright (deux
  navigateurs ; l'autre session est renvoyée vers la connexion ; l'ancien mot de passe est
  refusé et le nouveau accepté).

### Documentation de l'API en production
- `API_DOCS=false` retire `/docs`, `/redoc`, `/openapi.json` et la redirection de `/`.
- Elle reste active par défaut, donc en développement.
- `npm run api:schema` n'est pas touché : il appelle `app.openapi()` directement, sans passer
  par la route.

## 2026-12-23 — Publics emboîtés et types de séance (étape A1a : solveur)

Adaptation à une école publique (sections, groupes de TD, sous-groupes de TP). A1a couvre le
solveur, la validation, le score, le vérificateur, le générateur et le benchmark ; la base,
l'API, les imports, l'interface et les exports suivent en A1b.

### Retenu
- **Entités à plat**, chacune dans son propre espace d'identifiants : `Section`
  (`id`, `name`, `unavailable`), `Group` (+ `section_id`), `Subgroup` (`group_id`, `size`).
  - `Group.size` : obligatoire sans sous-groupes, interdit avec (l'effectif est alors la somme
    des sous-groupes). Codes `group_size_missing` / `group_size_with_subgroups`.
- **Atome** = un sous-groupe, ou un groupe sans sous-groupes (sous-groupe implicite, qui porte
  l'identité du groupe). C'est l'unité de conflit et de score.
- **Cours** : exactement un public parmi `section_id`, `group_id`, `subgroup_id` (erreur de champ
  `lesson_audience`), et un type `kind` ∈ `C`, `TD`, `TP`, `CI`. Pas de lien imposé entre type
  et niveau : un C peut viser un groupe (masters à un groupe, sections d'une seule classe).
- **Public d'un cours** = ses atomes ; effectif = somme de leurs effectifs ; indisponibilités
  = celles de ses sous-groupes, de ses groupes et de sa section (héritage descendant : un
  créneau fermé pour la section l'est pour tous ses atomes).
- **Type de salle**, toujours **un seul type résolu**, dans cet ordre :
  1. `Lesson.room_kind` (surcharge du cours) ;
  2. `Subject.room_kinds[kind]` (matière, pour ce type de séance, ex. TD d'anglais en labo de
     langues) ;
  3. `Subject.room_kind` (matière, tous types) ;
  4. `Instance.session_room_kinds[kind]` (établissement : C → `amphi`, TD → `standard`,
     TP → `lab_info`, CI → `standard` par défaut).
- **Conflit** : `AddAtMostOne` par (atome, jour, créneau). Une séance de section entre dans la
  liste de tous ses atomes : deux séances qui partagent un atome ne se chevauchent jamais ; les
  TP des sous-groupes A et B peuvent être en parallèle.
- **Condition de Hall toujours exacte** par créneau : pour une séance, les salles compatibles
  sont celles de son type résolu et de capacité ≥ l'effectif de tout son public. Un seul type
  par cours ⇒ ensembles emboîtés par capacité ⇒ une inégalité par seuil d'effectif, comme
  avant. Vérifié par un test (instances emboîtées aléatoires, séances d'une période : la phase
  des salles réussit toujours) et par l'égalité des optimums deux phases / direct.
  - Limite inchangée : les séances de plusieurs créneaux (blocs de 3 h des masters) relient
    deux créneaux, la phase 1 n'est alors qu'une relaxation (repli possible).
  - Accepter plusieurs types pour un cours (« amphi ou grande salle ») casserait
    l'emboîtement : non retenu.
- **Score** : `GROUP_GAP` (nom et poids inchangés) est compté **par atome** : les trous que vit
  un étudiant avec ses C, TD et TP. `Penalty.subgroup_id` (optionnel, `group_id` reste rempli) :
  les scores déjà enregistrés se relisent sans migration.
- **Indépendance** : `verify` et `score` refont l'expansion des publics et la résolution du type
  de salle à partir des données brutes (`verify.reach`, `verify.room_kind`), sans
  `solver.domain` ni `Audiences` de `solver.models`. Le vérificateur contrôle aussi la
  disponibilité de chaque section, groupe et sous-groupe concerné, par son nom.
- **Côté solveur**, chaque cours est résolu une fois (`domain.Need` : atomes, effectif, type de
  salle, créneaux bloqués).

### Compatibilité pendant A1a
- Les données actuelles restent valides **sans conversion** : `section_id` optionnel (un groupe
  sans section est seul dans sa section implicite), `kind` vaut `TD` par défaut, pas de
  sous-groupes. `Subject.room_kind` devient optionnel ; sans valeur, le défaut TD de
  l'établissement (`standard`) donne exactement les salles d'avant.
- **Garde-fou** : la base ne sait pas encore stocker sections, sous-groupes, types ≠ TD et
  surcharges de type de salle. L'API refuse ces valeurs à la création et à l'import (422,
  code `not_supported_yet`) plutôt que de les perdre en silence ; les schémas partiels de
  modification les refusent comme champs inconnus. Retiré en A1b.
- Migration `9d2f61a0c4e8` : `subject.room_kind` nullable (une matière sans type suit le défaut
  de l'établissement) ; sans elle, l'aller-retour import → export changeait `null` en
  `"standard"`.
- A1b rendra `section_id` et `kind` obligatoires, avec une conversion explicite des anciennes
  données (chaque groupe devient une section à un groupe, chaque cours un TD), y compris
  `data/samples`, la base de dev et les instantanés des runs passés.

### Porte ouverte pour A2
Les volumes semestriels et les séances par quinzaine (Q) ne touchent pas aux publics : la clé
de conflit (atome, créneau) deviendra (atome, parité de semaine, créneau).

## 2026-12-23 — Publics emboîtés de bout en bout (étape A1b : base, API, imports, écrans, exports)

### Retenu
- **La section devient obligatoire** (`Group.section_id`), dans le solveur comme en base. Plus
  de section implicite : un seul chemin de code, et l'interface montre toujours la section.
  `kind` garde son défaut `TD` : un cours sans type est un TD, sans ambiguïté, donc sans
  conversion.
- **Conversion explicite des anciennes données** (`solver.legacy.upgrade`) : chaque groupe sans
  section devient une section à un groupe, de même identifiant et de même nom (suffixe `-S2`
  si l'identifiant est déjà pris par une section). Elle ne s'applique jamais en silence :
  - import JSON et validation de l'API : la réponse liste les groupes convertis
    (`converted_groups`) et l'écran l'annonce ;
  - import Excel : une cellule Section vide donne le même résultat, avec un avertissement
    `excel_group_own_section` sur la ligne (le fichier reste importable) ;
  - base de dev et instantanés des runs passés : migration `f82479a9516e` (une section par
    groupe existant, `section_id` rempli puis NOT NULL ; instantanés JSON convertis). Le
    retour arrière refuse s'il existe des sous-groupes, des cours de section ou de
    sous-groupe ;
  - `data/samples` : `mini.json`, `s.json`, `m.json` convertis par `upgrade` seul (un test
    vérifie l'égalité avec la conversion). Nouveau `mini-nested.json` (une section, un groupe
    divisé en A/B, un cours magistral en amphi, un TP en labo), utilisé par Playwright.
- **Base** : tables `section`, `subgroup` (et leurs indisponibilités) ; `lesson` porte
  `section_id`, `group_id` ou `subgroup_id` avec la contrainte `ck_lesson_one_audience`
  (exactement un renseigné), `kind` et `room_kind` ; `subject.room_kind_c/td/tp/ci` ;
  `establishment.session_room_kinds` (JSONB). Un groupe divisé n'a pas d'effectif
  (`size` nullable) : c'est la somme de ses sous-groupes.
- **API** : CRUD sections et sous-groupes ; suppression refusée tant qu'un groupe, un
  sous-groupe ou un cours y fait référence ; `PATCH` d'un cours qui change de public efface
  les deux autres champs de public ; `GET/PUT /establishments/{id}/session-room-kinds`. Le
  garde-fou `not_supported_yet` d'A1a est retiré.
- **Excel** : feuilles optionnelles Sections, Sous-groupes et « Types de séance » ; colonnes
  Section et Effectif (optionnels) dans Groupes ; Salle C / TD / TP / CI dans Matières ;
  Section, Groupe, Sous-groupe, Type, Type de salle dans Cours (un seul des trois publics).
  Un ancien classeur (sans ces feuilles ni colonnes) s'importe toujours.
- **Écrans** : pages Sections et Sous-groupes ; un seul champ « Public » par cours
  (section, groupe ou sous-groupe) ; types de salle par type de séance dans Paramètres. Dans la
  vue d'un groupe, le cours de sa section occupe toute la colonne du jour, et les séances de
  ses sous-groupes sont côte à côte (une voie par sous-groupe), chacune avec son badge C / TD /
  TP / CI. Les exports PDF et Excel suivent la même disposition (colonnes fusionnées).

### Durée de génération selon la taille
L'expérience sur la taille U (600 s, `docs/benchmarks.md`) montre un écart à la borne de 62 % à 30 s,
22 % à 300 s et 18 % à 600 s : 30 / 60 / 120 s ne suffisent pas aux grandes instances.
- `GET /establishments/{id}/solves/durations` calcule le nombre de séances par semaine (somme
  de `sessions_per_week`) et renvoie les trois durées proposées et celle par défaut.
- Réglages (`app/config.py`, variables d'environnement, voir `.env.example`) :

  | Réglage | Défaut | Rôle |
  |---|---|---|
  | `SOLVE_LARGE_SESSIONS` | 500 | à partir de ce nombre de séances, l'instance est grande |
  | `SOLVE_DURATIONS_SMALL` | `[30,60,120]` | Rapide / Standard / Approfondi |
  | `SOLVE_DEFAULT_SMALL` | 60 | |
  | `SOLVE_DURATIONS_LARGE` | `[60,300,600]` | Rapide / Standard / Qualité maximale |
  | `SOLVE_DEFAULT_LARGE` | 300 | |

  Le démarrage refuse une configuration incohérente (défaut absent des durées proposées, durée
  hors de `1..SOLVE_MAX_TIME_LIMIT_S`).
- **« Arrêter et garder la meilleure solution »** : pendant une génération, le bouton Annuler
  prend ce libellé (FR et AR) dès qu'une solution a été reçue. Même appel (`cancel`) : le
  worker arrête la recherche et enregistre la meilleure solution trouvée, vérifiée, avec la
  raison `CANCELLED`. Avant la première solution, il reste « Annuler ».

## 2026-12-24 — Volumes semestriels et séances une semaine sur deux (étape A2)

### Modélisation dans le solveur
- **Cycle de deux semaines** : une instance avec au moins une séance Q (`fortnightly_sessions`)
  a `cycle = 2` ; chaque candidat porte une semaine (A ou B). Une séance hebdomadaire occupe
  ses créneaux dans les deux semaines, une séance Q dans une seule, choisie par le solveur. La
  clé de conflit devient (atome / enseignant / salle, semaine, jour, période).
- **Condition de Hall par semaine** : la première phase (affectation des salles) et le contrôle
  de capacité raisonnent semaine par semaine ; les deux phases restent exactes (même optimum
  que le modèle direct, vérifié par les tests d'égalité).
- **Rupture de symétrie** : A et B sont interchangeables ; la première séance Q est placée en
  semaine A, ce qui divise l'espace de recherche par deux sans perdre de solution.
- **Vérificateur et score** indépendants, calculés semaine par semaine (`ViolationKind.BAD_WEEK`
  pour une séance hebdomadaire mal étiquetée ou une Q sans semaine).
- Sans séance Q, `cycle = 1` : le modèle, le score et les sorties sont exactement ceux d'avant.

### Score affiché
L'objectif du solveur reste la somme A + B (entier). Le score affiché (rapport, historique,
interface, exports) est la moyenne par semaine, (A + B) / 2, avec une décimale si besoin
(« 76,5 par semaine »), pour rester comparable aux générations sans Q. Le détail A / B reste
dans le rapport (par critère et par pénalité).

### Volumes semestriels
- Un cours donne soit son rythme (`sessions_per_week` + `fortnightly_sessions`), soit son volume
  en heures (`volume_h`, multiple de 0,25). Le volume l'emporte : il est converti par la table
  des rythmes de l'établissement, dont la clé est le couple (volume, durée de séance). Un
  volume absent de la table est une erreur claire (`volume_no_rhythm`), jamais une
  approximation.
- Réglage par établissement (`GET/PUT /establishments/{id}/semester`) : date de début, nombre
  de semaines (14), durée d'une période (1,5 h) et table des rythmes.
- **Table par défaut** : les lignes relevées dans l'école de gestion publique étudiée (7 h → Q,
  14 h → Q, 21 h → 1, 42 h → 2) et trois lignes **calculées, à confirmer** (10,5 h → Q,
  31,5 h → 1+Q, 63 h → 3), marquées comme telles dans l'interface (`to_confirm`).
- **Excel** : une seule colonne « Rythme » (2, Q, 1+Q ; l'ancien nom « Séances par semaine »
  reste accepté) et une colonne « Volume (h) », l'une ou l'autre ; feuille optionnelle
  « Rythmes ». L'aller-retour Excel garde la table des rythmes mais pas le nombre de semaines
  ni la durée d'une période (réglages de l'écran Paramètres).

### Interface et exports
Étiquette « Q · sem. A / B » ; les deux séances Q qui alternent sur un même créneau partagent la
case, chacune sur une demi-hauteur. Le PDF et l'Excel suivent la même disposition.

### Tests lourds
Marqueur pytest `slow` (tests aléatoires, force brute, égalité des optimums deux phases /
direct). La CI des push les lance sur une partie des seeds (`tests/seeds.py`) ; le workflow
planifié `nightly.yml` les lance tous chaque nuit (`EDT_FULL_TESTS=1`). Aucun cas n'est retiré.

### Garde-fou retiré
Le refus temporaire des séances Q côté API (`not_supported_yet`) disparaît : la base stocke
`volume_h`, `fortnightly_sessions` et la semaine de chaque affectation.

### Benchmark
Voir « Taille U-Q » dans `docs/benchmarks.md` : à 120 s, le score par semaine reste du même
ordre que sans Q, sans repli et sans violation.

## 2026-12-24 — Données réelles : extraction de l'EDT publié et comparaison (phase B)

Objectif : mesurer EDT-Optim sur l'emploi du temps réel de l'école de gestion publique étudiée
(PDF publié du semestre 1, une page par groupe), sans qu'aucune donnée réelle n'entre dans le
dépôt.

### Données réelles hors du dépôt
- Tout ce qui vient du PDF réel (extraction, instance, résultats, rapport, table des
  pseudonymes) va dans `private/` à la racine, ignoré par git. Le dépôt contient l'outil
  (`backend/pdf_extract`), ses tests sur un PDF **synthétique** aux noms inventés, et des
  chiffres agrégés dans `docs/benchmarks.md`.
- **Pseudonymes stables** : enseignants `ENS-001…`, salles `SAL-001…`. La table (nom réel →
  pseudonyme) est relue et complétée d'une lecture à l'autre ; les nouveaux noms sont numérotés
  après le plus grand numéro, dans l'ordre trié.
- **Garde-fou** (`backend/tests/test_private_data.py`) : contrôle principal, là où la table
  existe, chaque nom d'enseignant (dans les deux sens de lecture, l'arabe d'un PDF étant en
  ordre visuel) est cherché dans tous les fichiers suivis et tous les messages de commit ; les
  étiquettes de salle génériques (« Salle 09 », « Amphi 02 », « Labo ») ne désignent personne
  et ne sont pas cherchées. Partout (CI comprise) : rien de suivi sous `private/`, aucun PDF
  hors de la fixture, écriture arabe seulement dans une liste blanche explicite de fichiers.

### Extraction (`pdf_extract.extract`)
- **pdfplumber** (extra `pdf`, MIT ; PyMuPDF écarté pour sa licence AGPL) : les cellules sont
  trouvées par les traits du tableau, donc l'étendue d'une séance vient de sa cellule.
- Une cellule peut porter plusieurs séances (TP des sous-groupes A et B en parallèle). Cas lus :
  badges et étiquettes coupés sur deux lignes, étiquette du groupe entier (masters), étiquette
  de sous-groupe seule sous un TP par quinzaine d'un autre sous-groupe (A et B alternent). Le
  reste est gardé comme « non lu », jamais deviné.

### Construction (`pdf_extract.build`)
- **Grille** : du lundi au samedi, les six créneaux de 1h30 publiés, deux blocs. Une séance qui
  n'est ni un créneau ni deux créneaux consécutifs d'un bloc est **exclue de l'instance et de
  l'EDT actuel** : les trois EDT comparés portent exactement sur les mêmes séances.
- **Une séance imprimée sur plusieurs pages est lue une fois** (même jour, horaire, matière,
  enseignant, salle, type, badge Q). Une séance Q imprimée à l'identique sur deux pages se lit
  de même : le PDF ne distingue pas une séance commune de deux séances alternées.
- **Sections** d'après les noms imprimés (`1 IAG 11` à `13` → `1 IAG 1x`, `3 Mkg 1` et `2` →
  `3 Mkg`). Les groupes reliés par des séances communes donneraient moins de sections, plus
  grandes, et environ trois fois plus d'exclusions. Une séance d'une partie de section ou de
  plusieurs sections (un seul public par cours) est exclue.
- **Cours** = public, matière, enseignant, type, durée, type de salle (celui des salles
  utilisées aujourd'hui). Deux séances d'un même cours le même jour (interdit par le solveur)
  deviennent deux cours.
- **Non reconstruit, hypothèses** : effectifs (30 par groupe, 15 par sous-groupe) ; capacité
  d'une salle = le plus grand public qu'elle accueille aujourd'hui ; aucune indisponibilité ;
  semaine A/B des séances Q (A, sauf collision avec une séance Q déjà en A) ; identité d'un
  enseignant par son nom imprimé.

### Diagnostic et scénarios (`pdf_extract.compare`, `python -m pdf_extract`)
- L'EDT actuel passe par `verify()` et `score()`.
- **Libre** : contraintes connues seulement. **Prudent** : chaque enseignant n'enseigne que les
  jours où il enseigne aujourd'hui (les indisponibilités réelles ne sont pas dans le PDF).
  300 s et 600 s chacun, résultats vérifiés.
- Créneaux tardifs (16h30–18h) et samedi : **métriques du rapport, pas encore des critères
  souples**. Le rapport signale tout EDT généré moins bon que l'actuel sur ces points ; dans
  ce cas, des critères souples seront ajoutés avant toute présentation.

## 2026-12-24 — Créneaux fermés, critères tardif et samedi (phase B, suite)

Le premier rapport de comparaison a montré des EDT générés moins bons que l'EDT publié sur
deux points : plus de séances sur le dernier créneau, et des séances le samedi après-midi,
où l'école n'en tient jamais.

### Créneaux fermés : contrainte dure, dans la grille
- `TimeGrid.closed` : les créneaux où **personne** n'a cours (samedi après-midi pour l'école
  étudiée). Ce n'est pas une préférence : retirés des candidats de chaque cours (aucune
  variable), revérifiés par `verify()` (`CLOSED_SLOT`), comme une indisponibilité.
- Stockés avec la grille (colonne JSONB `time_grid.closed`), saisis dans l'éditeur de grille,
  dans le classeur Excel en lignes « Établissement » sans identifiant de la feuille
  « Indisponibilités et vœux ». Une case fermée est affichée avec le mot « Fermé ».

### Critères souples `LATE_SLOT` et `SATURDAY`
- `late_slot` : par séance qui occupe le **dernier créneau de la grille** (16h30–18h à
  l'école étudiée). `saturday` : par **période** de séance le samedi. Mêmes unités que les
  métriques du rapport, pour comparer directement avec l'EDT publié.
- Termes linéaires sur les placements, comme `teacher_avoid` : pas de variable nouvelle.
  Recomptés indépendamment par `score()` ; objectif = score à l'optimum (tests aléatoires,
  qui activent désormais tous les critères).
- **Poids par défaut 0** : rien ne change pour les établissements existants ni pour les
  benchmarks. L'école étudiée reçoit des poids calibrés (`pdf_extract.build.WEIGHTS`) :
  les plus petits qui gardent l'EDT généré au niveau de l'EDT publié ou mieux sur ces deux
  points, en perdant le moins possible sur les trous et les jours de présence
  (essais : `docs/benchmarks.md`).

### Tests d'équivalence des deux modes, calibrés sur 2 cœurs
- Cause des échecs intermittents : ces tests exigeaient que le mode DIRECT **prouve** son
  optimum avant une limite de temps réel, et ce temps de preuve dépend des cœurs. Mesuré en
  épinglant 2 cœurs (le runner d'un dépôt privé) : 36 s à plus de 120 s pour le cas réaliste
  S seed 2 (10 s sur 16 cœurs). Moins de workers, ou les coupes de capacité de Hall ajoutées
  au mode DIRECT, rendent la preuve plus lente, pas plus rapide.
- Correction, sans relance ni limite élargie pour la CI des push : des cas mesurés sur 2 cœurs
  avec une marge d'environ 25 fois la limite (cas emboîté seed 5 ; quinzaine seeds 0, 2, 3).
  Les cas difficiles (réaliste S seed 2, quinzaine seeds 1 et 5) passent dans le run de nuit,
  mêmes assertions, limite large (un solve s'arrête dès que son optimum est prouvé). Aucun cas
  retiré.

## 2026-12-25 — Publication et versions (phase C, item 1)

Un EDT généré n'est pas encore l'EDT de l'établissement : il faut le publier, le corriger à la
main après publication sans perdre la trace de ce qui a changé, et savoir ce qui change pour
chaque groupe et chaque enseignant.

### Semestres et versions
- `term` (semestre) : libellé et date de début, propre à l'établissement. Aucun semestre
  n'est créé par la migration : le libellé est saisi dans la langue de l'utilisateur, au
  premier brouillon.
- `timetable_version` : un EDT d'un semestre, avec sa copie de l'instance (`instance_snapshot`)
  et ses séances (`version_assignment`). Créée en brouillon depuis un calcul réussi ou depuis
  une autre version (« Réviser »). Numérotée dans son semestre (v1, v2…).
- États : `draft` → `published` → `archived`. **Une seule version publiée par semestre**,
  garantie par un index unique partiel (`WHERE status = 'published'`) : deux publications
  simultanées, une seule passe. Publier archive l'ancienne publiée.
- Une version publiée ou archivée ne change plus et ne se supprime jamais : on la révise en
  brouillon, puis on publie le brouillon. Seul un brouillon se supprime.
- Le calcul ne touche jamais une version : régénérer après publication donne un nouveau
  calcul, dont on fait un brouillon ; la publication montre ce qui change par rapport à la
  version publiée.
- Publier, réviser, modifier, supprimer : admin seulement. Un lecteur voit les versions
  publiées et archivées, jamais les brouillons (404, comme une version inconnue).
- Avant publication, `verify()` revérifie la version : zéro conflit.

### Modifications manuelles d'un brouillon
- Trois types dans cet item : **déplacer** une séance (jour, créneau, semaine A/B pour une
  séance de quinzaine, et salle si besoin), **changer la salle**, **changer l'enseignant**.
  Ni ajout ni suppression : les volumes viennent de l'instance, ils seront modifiés avec
  l'édition de l'instance.
- Le changement d'enseignant porte sur le **cours** (toutes ses séances) : dans le modèle du
  solveur, l'enseignant appartient au cours ; la version modifie sa copie de l'instance.
  `verify()` contrôle les conflits et les indisponibilités du nouvel enseignant.
- Chaque modification passe par `verify()` sur toute la version : une violation nouvelle,
  et la modification est refusée (409, rien n'est écrit). Les contraintes dures ne sont
  jamais corrigées après coup.
- Concurrence : `timetable_version.revision`, incrémenté à chaque modification. La requête
  envoie la révision lue ; si elle a changé, 409 et rien n'est écrit.
- Avant de valider, le dialogue montre l'effet sur le score, calculé par `score()`
  indépendant : variation par critère et publics concernés (enseignants, groupes,
  sous-groupes dont les pénalités changent, plus ceux du cours modifié).

### Journal des modifications (`timetable_edit`)
- Rempli dès le premier jour, pour l'apprentissage des préférences plus tard : qui, quand,
  type, séance, avant / après, `after_publication` (le brouillon révise une version publiée),
  score avant / après (total et par critère), motif facultatif.
- Faits bruts seulement ; les caractéristiques pour l'apprentissage en seront tirées plus
  tard. Le journal survit à la suppression de son brouillon (`version_id` mis à NULL).

### Changements entre deux versions
- Module pur `app.versions.diff` (ni FastAPI ni base) : ajout, suppression, déplacement
  (jour, créneau, semaine), changement de salle, d'enseignant ; une séance peut cumuler
  plusieurs changements.
- Les séances d'un même cours sont appariées **par contenu**, pas par numéro : un nouveau
  calcul peut permuter les séances d'un cours, ce qui donnerait de faux déplacements.
  Séances identiques d'abord, puis les plus proches.
- Chaque changement porte les groupes concernés (avant et après) et les enseignants (ancien
  et nouveau) : vues par groupe et par enseignant.

### Reporté à plus tard
- **Remplacement ponctuel d'un enseignant sur une seule séance** (absence, rattrapage) :
  aujourd'hui le changement d'enseignant porte sur tout le cours. Il demandera une
  affectation d'enseignant par séance dans la version, vérifiée par `verify()` comme le reste.

## 2026-12-25 — Vue étudiant publique (phase C, item 2)

Les étudiants consultent l'EDT publié de leur groupe sans compte, sur téléphone, depuis un
lien ou un QR code affiché dans l'établissement, et s'abonnent à leur calendrier.

### Accès par jeton
- Un jeton par établissement (`public_link`) : 32 octets aléatoires (`secrets.token_urlsafe`),
  lien `/p/<jeton>`, QR d'un groupe `/p/<jeton>?g=<groupe>`. Un admin le crée, le régénère
  (l'ancien cesse aussitôt de marcher : les QR imprimés aussi) ou le révoque.
- Stocké **en clair** : l'admin doit pouvoir réafficher le lien et réimprimer les QR. Il ne
  donne que la lecture de ce qui est déjà affiché au mur ; un haché obligerait à régénérer
  (donc à réimprimer) à chaque impression.
- Pas d'énumération : jeton inconnu ou révoqué, groupe inconnu, aucune version publiée,
  même réponse 404. Les groupes ne sont listés qu'avec un jeton valide ; les établissements,
  jamais.
- Seulement la version publiée, par un schéma public en liste blanche : grille, séances
  (jour, créneau, semaine, matière, type, salle, enseignant, public), date de publication.
  Ni brouillon, ni score, ni journal, ni note, ni auteur, ni indisponibilités. Les noms des
  enseignants sont affichés, comme sur les PDF.

### Calendrier du semestre : semaines de cours et vacances
- `term` reçoit `ends_on` et `holiday_weeks` (les lundis des semaines sans cours).
- **Les semaines A/B se comptent sur les semaines de cours**, pas sur le calendrier : la
  première semaine de cours (celle de `starts_on`) est A, la suivante B, et une semaine de
  vacances ne compte pas. Compter sur le calendrier inverserait A et B pour tout le reste du
  semestre après une vacance d'un nombre impair de semaines.
- Un seul module pur (`app.public.calendar`) dit, pour une date, si l'on est avant, pendant
  (semaine de cours n, A ou B), en vacances ou après le semestre, et donne les occurrences
  datées de chaque séance. La vue publique (« semaine A/B », « semaine prochaine »,
  « Vacances ») et l'abonnement .ics l'utilisent tous deux.
- `.ics` : un `VEVENT` par occurrence datée, pas de `RRULE` (`INTERVAL=2` ne sait pas sauter
  une vacance). UID stable : (semestre, cours, séance, semaine de cours) ; une republication
  met à jour les mêmes événements. Fuseau `Africa/Tunis` (UTC+1, sans heure d'été). Générateur
  écrit à la main (RFC 5545) : pas de dépendance.
- Pas de `.ics` pour un semestre sans date de début ou de fin. Jours fériés isolés : plus tard.

### Protection
- **Limite par IP large** : tous les étudiants d'un campus peuvent sortir par une seule IP
  (Wi-Fi, NAT) et, juste après une publication, des centaines d'appels arrivent dans la même
  minute. Limite par IP de l'ordre de quelques milliers d'appels par minute (pages et 304
  compris) : elle arrête un robot qui boucle, pas une classe. Redis indisponible : on sert
  quand même (fail-open), contrairement à la connexion (fail-closed).
- Cache : `ETag` (jeton, versions publiées, groupe, sous-groupe), `Cache-Control: private,
  no-cache` : revalidation à chaque fois (304 bon marché), révocation immédiate, aucun cache
  partagé ne garde une réponse liée au jeton.
- En-têtes : `X-Robots-Tag: noindex, nofollow, noarchive`, `Referrer-Policy: no-referrer` (le
  jeton est dans l'URL), `X-Content-Type-Options: nosniff`, `frame-ancestors 'none'`.
  `robots.txt` exclut `/p/`. Le jeton est masqué dans le journal d'accès.
- QR codes : `segno` (pur Python, sans dépendance), en SVG à l'écran et dans le PDF imprimable
  (une page par groupe, worker d'export).

## 2026-12-25 — Charte par établissement (phase C, item 4)

### Ce que la charte change, et ce qu'elle ne change pas
- La charte remplace les **couleurs d'interface** et la **typographie**. La mosaïque, les
  tuiles et les animations restent ; les couleurs des matières ne changent pas.
- Trois rôles : **primaire** (actions : boutons, anneau de focus), **secondaire** (sélection :
  onglets, segments, élément actif, liens), **accent** (mise en avant : score, badges de
  statut, bloc « Ce qui a changé »). Les fonds Zellige (nuit et jour) ne changent pas.
- Elle s'applique à l'interface d'un établissement (`/e/[id]`), à sa vue publique (`/p/[token]`),
  aux PDF d'emploi du temps et aux feuilles de QR codes. Pas à l'export Excel, ni aux pages hors
  établissement (connexion, choix de l'établissement).
- Sans charte, rien ne change : les valeurs Zellige d'origine sont servies telles quelles.

### Contraste garanti, par correction automatique
- Chaque couleur saisie est vérifiée sur **tous les fonds de chaque thème** (nuit, jour,
  impression) : au moins 4,5:1 (AA texte), car la même couleur sert de texte et de fond de
  bouton. L'encre posée dessus (blanc ou presque noir) atteint aussi 4,5:1.
- Une couleur qui ne passe pas est **corrigée, pas refusée** : on ne change que sa luminosité
  (OKLCH), la teinte est gardée ; la saturation ne baisse que si la couleur sort de la gamme
  sRGB. Un établissement garde ainsi sa couleur de marque, éclaircie pour le thème nuit ou
  assombrie pour le papier. L'administration voit chaque correction (« #0069B4 → … , thème
  nuit »).
- On stocke les couleurs saisies ; les couleurs servies sont calculées à la lecture par une
  fonction pure (`app.branding`), épinglée par des tests. Un seul calcul, côté serveur :
  l'aperçu de l'écran Paramètres appelle l'API.

### Polices : un catalogue fermé
- Quatre paires latin / arabe, toutes sous licence OFL, servies localement (woff2 pour le web,
  TTF pour WeasyPrint), chaque fichier réduit à son écriture : Inter / Cairo, Reem Kufi / Kufam,
  Poppins / Tajawal, Montserrat / Alexandria. Choix séparé pour les titres et le texte.
- **Une police arabe n'entre au catalogue qu'après le test d'extraction** : un PDF généré avec
  elle doit rendre le texte arabe d'origine à l'extraction. Noto Kufi Arabic en est exclue
  (elle cassait cette extraction, phase B).
- Thème prêt « Océan » : #0069B4, #33AACF, #F09028, Poppins pour les titres, Montserrat pour le
  texte. Aucun nom ni logo d'établissement réel dans le dépôt.

### Logo : PNG seulement
- PNG ≤ 256 Ko et ≤ 1024 × 1024 px, vérifié puis **ré-encodé** par Pillow (métadonnées et
  blocs annexes supprimés), stocké en base (`establishment_logo`). Pillow devient une
  dépendance déclarée (il était déjà là, par WeasyPrint).
- Servi par l'API avec `ETag` (empreinte SHA-256) ; dans les PDF, inclus en data URI (le worker
  d'export ne lit pas la base). Il remplace la mosaïque dans l'en-tête ; le pied de page garde
  « EDT-Optim ».

### Rendu côté serveur
- Les variables CSS de la charte sont dans le **HTML initial** de `/e/[id]` et `/p/[token]` :
  le layout Next.js lit la charte auprès de l'API avant de répondre. Un étudiant qui scanne un
  QR code ne voit jamais les couleurs par défaut, même sans JavaScript. Pas de cache dans le
  navigateur. Pour la limite par IP, le serveur Next transmet l'adresse du visiteur
  (`X-Forwarded-For`).

### Reporté à plus tard
- **Logo SVG** : un nettoyeur SVG écrit à la main est la partie la plus risquée (XSS sur une
  page publique). À reprendre avec une bibliothèque éprouvée ou une conversion en PNG.

## 2026-12-25 — Noms de groupes à l'import (phase C, item 5)

Les noms de groupes d'un établissement ne sont pas homogènes : espaces, casse, séparateurs,
abréviations (« 1Fin24 », « 1 FIN 24 », « 3 Logi 1 » pour « 3 Logistique 1 »), et la même
section écrite de plusieurs façons. L'import Excel propose des regroupements ; **rien n'est
appliqué sans la décision de l'administration**.

### Découpage d'un nom
- Fonction pure `app.naming` (ni FastAPI ni base) : orthographe normalisée (formes de
  compatibilité, chiffres arabes ٠–٩, ponctuation, espace entre chiffres et lettres), clé de
  comparaison (sans casse ni accents), parties **niveau / filière / numéro**.
- Un nom qui n'a pas cette forme (nom libre, nom en arabe) n'est comparé qu'à l'identique,
  après normalisation ; il n'est jamais découpé.

### Deux sortes de propositions
- **Même groupe** : deux orthographes d'un groupe, dans la feuille Groupes ou dans une
  référence d'une autre feuille. *Sûre* quand les clés sont égales (« Confirmer les
  propositions sûres » en un clic) ; *probable* quand une filière abrège l'autre, même niveau et
  même numéro (une confirmation par proposition). Le nom gardé par défaut est celui de la
  feuille Groupes ; on ne reformate jamais un nom de nous-mêmes.
- **Section** : groupes enseignés ensemble, pour les groupes sans section dans le fichier.
  - La preuve la plus forte est le **cours partagé** : le même cours C (matière, enseignant,
    rythme, durée, type de salle) écrit une fois par groupe. Les groupes reliés par des cours
    partagés forment une proposition (composantes connexes, comme `pdf_extract`), avec sa
    raison : « partagent 4 cours ».
  - Sans cours partagé, la règle du nom : même niveau, même filière et, pour un numéro à deux
    chiffres, même premier chiffre (« 1 Fin 21 » à « 1 Fin 24 » : « 1 Fin 2x »). Raison :
    « même niveau et filière ».
  - **Si les deux règles se contredisent** (les noms coupent la composante, n'en prennent
    qu'une partie ou vont au-delà), la proposition montre les deux, et l'administration choisit
    l'une ou aucune.
  - Une section confirmée **fusionne ses cours partagés** en un cours de section, quand le
    cours est écrit une fois pour chacun de ses groupes. Sinon l'enseignant ferait le même cours
    autant de fois qu'il y a de groupes.

### Décisions mémorisées
- Table `group_alias`, par établissement, par clé de nom : une décision vaut pour toutes les
  orthographes d'un même nom. Les acceptations et les refus sont gardés.
- À l'import suivant, une correspondance acceptée est appliquée et affichée « mémorisée »
  (l'administration peut l'écarter pour cet import) ; une proposition refusée ne revient pas.
  Paramètres : liste des correspondances, suppression.
- La preview reste sans état : les décisions repartent avec le fichier (champ `naming`) ;
  elles ne sont enregistrées qu'avec l'import (`POST .../excel/import`, corps
  `{instance, naming}`), dans la même transaction. Sans champ `naming`, la preview applique
  les décisions mémorisées ; avec, exactement celles envoyées.
- Un refus porte sur une option : dans un conflit, refuser le côté « noms » laisse le côté
  « cours partagés » proposé (et inversement).
- API : `GET` et `DELETE .../group-aliases` (admins).
- Une orthographe confirmée vaut aussi sur la feuille « Indisponibilités et vœux », qui
  n'a pas de propositions : même orthographe, ou autre orthographe du même nom. La ligne
  est lue avec un avertissement (`excel_group_alias`), jamais en silence.

### Périmètre
- Import Excel seulement. L'import JSON (notre format) et `pdf_extract` ne changent pas.
- **CRESUS** : aucun export réel, rien de codé. Format d'entrée proposé dans
  `docs/cresus-format.md`, à demander à l'établissement.

## 2026-12-26 — Scénarios what-if et tableau de bord (phase D, item 1)

Question posée : « que se passe-t-il si on retire une salle, si un enseignant n'est plus
disponible le lundi, si on ouvre le samedi matin ? » Un scénario y répond sans toucher aux
données de l'établissement.

### Le scénario
- Une **base figée** : la version publiée du semestre (ou un brouillon choisi), copiée à la
  création. Ni les données vivantes ni la version ne sont modifiées.
- Une liste de **changements nommés**, typés (`solver.scenario`) : ajouter / retirer une
  salle, indisponibilité d'un enseignant, fermer / ouvrir un créneau (un jour hors grille
  est ajouté), changer un poids, ajouter un groupe « comme le groupe X » (même section,
  sous-groupes et cours copiés, mêmes enseignants ; ids suffixés par celui du groupe).
- `apply_changes` travaille sur une copie ; un changement inapplicable (id inconnu ou
  pris) est signalé avec sa position et ignoré ; le résultat est validé comme toute
  Instance (ex. une section plus grande sans amphi assez grand est refusée tout de suite).
- Les changements restent modifiables après un calcul : les anciens résultats sont gardés
  et marqués « obsolète ».

### Comparaison équitable : le témoin
- Comparer un scénario re-résolu à la version publiée (modifiée à la main, autre run) n'est
  pas équitable : un scénario paraîtrait meilleur parce que le solveur repart de zéro.
- Chaque scénario est comparé à un **témoin** : la même base, sans changement, résolue avec
  la même durée. Le témoin est calculé une fois par base figée et par durée, puis réutilisé
  (même empreinte de la base, même durée, même graine, même mode ; un témoin échoué ou
  annulé est recalculé). Il est envoyé au worker avant le scénario.
- La version publiée est affichée à titre d'information, dans une colonne séparée.
- **Bruit** : deux runs identiques diffèrent de 2 à 3 %. Un écart relatif sous le seuil
  (`SCENARIO_NOISE_THRESHOLD`, défaut 0,03) est affiché « écart non significatif ». L'écart
  est rapporté à la valeur du témoin, au moins 1 (un compte qui passe de 0 à 2 compte).
- Indicateurs (`solver.metrics`, communs avec le rapport de l'école étudiée) : score, trous par étudiant,
  trous par enseignant, jours de présence (enseignants, étudiants), séances tardives,
  samedi ; l'occupation des salles est affichée sans verdict (retirer une salle l'augmente
  mécaniquement). Calculés à la lecture, non stockés.

### Infaisabilité expliquée, sans LLM
- Comptes sûrs (`solver.diagnosis.prechecks`) : un cours sans créneau possible, moins de
  jours possibles que de séances (une séance par jour au plus), un enseignant ou un public
  chargé au-delà de ses créneaux libres, pas assez de salles d'un type.
- Pour un scénario : quels **changements** bloquent. On retire chaque changement seul et on
  reteste (10 s chacun, 60 s en tout) ; sinon tous ensemble (« ensemble »). C'est un noyau,
  mais exprimé dans les termes de l'admin (ses changements).
- Pas de noyau d'hypothèses CP-SAT sur les familles de contraintes : les indisponibilités
  et les créneaux fermés filtrent les domaines (`solver.domain`), ce ne sont pas des
  contraintes. Il faudrait un autre modèle, plus lent pour chaque calcul.
- Trois causes au plus, la plus sûre d'abord. Un test indécis (temps écoulé) ne conclut
  jamais à « faisable ».
- Temps écoulé sans solution : « aucune solution trouvée dans le temps donné », jamais
  « impossible ».

### Tableau de bord
- Par semestre, calculé à la lecture : les indicateurs de la version publiée (les mêmes que
  ceux des scénarios), l'occupation des salles par créneau, la semaine de chaque enseignant
  (créneaux, jours de présence, trous) et l'état de chaque scénario (mieux / moins bien que
  son témoin, obsolète, impossible, pas calculé).
- Occupation : carte de chaleur à une seule teinte (la couleur « mise en avant » de la
  charte mêlée à la surface), plus foncée = plus pleine ; un créneau fermé porte une icône.
  Enseignants : barres horizontales classées, une seule série, valeur au bout. Chaque
  graphique a une vue tableau et donne ses nombres au survol comme au clavier : aucune
  valeur n'est réservée à l'infobulle ni à la couleur.

### Calculs, accès, brouillon
- Un seul calcul actif par établissement, scénario ou non (index unique existant) ; le
  témoin n'en fait pas partie (il tourne à côté de son scénario).
- La liste des calculs de l'écran « Générer » ne montre que ceux des données ; ceux des
  scénarios sont dans leur scénario.
- Lecteurs : lecture du tableau de bord et des scénarios ; admins : création et calculs.
- Un scénario appartient à un semestre (supprimé avec lui).
- Un scénario devient un brouillon par le flux existant (`POST .../versions` avec le
  `run_id`). Le brouillon garde l'instance du scénario. **Publication protégée** : si la
  version dépend de changements absents des données (ex. une salle ajoutée qui n'existe
  pas), la publication affiche ces changements et exige une confirmation explicite.

## 2026-12-27 — Contraintes en langage naturel (phase D, item 2)

Une phrase (français, arabe, darija en lettres arabes ou latines) devient des changements
typés existants (indisponibilité, créneau à éviter, créneau fermé ou ouvert, salle retirée,
poids), à valider un par un. Jamais un emploi du temps : le solveur reste seul à en produire.

### Chaîne de lecture
- **Règles d'abord** (`nlp.rules`), sans modèle : prudentes, elles ne répondent que pour une
  forme connue et passent la main sinon (« ou », « sauf », une date, « semaine »…).
- **Puis un modèle**, s'il y en a un : Ollama (local) ; Groq (en ligne) seulement si
  l'établissement l'a activé. Réponse en JSON structuré, validée par Pydantic, puis contrôlée
  (ids connus, jours de la grille, périodes, essai à blanc sur l'instance). Une réponse
  refusée est renvoyée une fois avec les erreurs ; refusée encore, elle devient une question.
- Un nom ambigu ou inconnu devient une question avant tout modèle : jamais de devinette.

### Ce qui sort
- **Toujours pseudonymiser, même pour Ollama.** Le modèle reçoit la phrase où chaque nom
  reconnu est remplacé par un alias (T1, R2… dans l'ordre de l'instance) et, comme contexte,
  les alias et la grille, rien d'autre. Alias plutôt qu'ids : les ids sont tapés par les
  admins et peuvent être des noms. La réponse revient avec les vrais ids.
- **En ligne, masquage en plus** : tout mot qui n'est ni du lexique, ni un nombre, ni un alias
  devient X1, X2… Un nom que la reconnaissance a manqué ne sort pas. Le modèle comprend un peu
  moins (un verbe inconnu est masqué aussi) : c'est le prix accepté.
- Les mots arabes du traitement sont tous dans `backend/nlp/lexicon.py` (liste autorisée du
  test des données réelles), comme le jeu d'évaluation `data/nlp/eval.jsonl` (noms inventés).

### Matin et après-midi
- La limite est la **pause la plus longue de la grille** (à égalité, la plus proche de midi) :
  12h40 dans l'école étudiée, sans question. La carte de confirmation montre les créneaux exacts, l'admin
  corrige si besoin. Sans pause : une période qui commence avant midi est du matin.
- Heures sans « h » : 1 à 6 veulent dire 13 à 18 h (« ba3d 3 » = après 15 h).
- Verbes d'enseignement : « ne pas enseigner » = indisponible (« ما يقريش », « ma y9rich »,
  « ما يدرّسش », « لا يدرّس », « n'enseigne pas »), lu par les règles ; la forme positive est
  un mot connu (jamais masqué ni pris pour un nom). Le prompt du modèle a un glossaire de ces
  verbes.
- **« Seulement » + jours, lu par les règles** (« disponible seulement lundi », « n'enseigne
  que le mardi », « y9ra ken nhar ethleth », « فقط », « برك ») : disponible seulement alors,
  donc indisponible sur **tout le reste de la grille** (les autres jours, et les autres
  créneaux d'un jour cité avec une heure) ; avec « préfère », évité au lieu d'indisponible.
  La carte liste les jours concernés. « Que » ne vaut « seulement » qu'après un « ne ».
  Tout autre « seulement » est une question aux règles, jamais un modèle : « absent seulement
  lundi » (sens inverse), une salle, pas de nom, pas de jour.
- **Dates précises : pas encore gérées, dit clairement.** Seule la semaine type existe. Une
  date (« 12/03 », « 3 avril », « demain », « غدوة », « la semaine prochaine », « lundi
  prochain », « الاثنين الجاي ») donne la question `one_off_date`, avant tout autre examen :
  aucun changement proposé, aucun modèle appelé. La carte propose d'ouvrir le formulaire (celui
  de l'enseignant nommé, ou celui des changements du scénario). « Jeya » avant un jour n'est
  pas une date (« jeya nhar letnin » : elle vient lundi) : seul « prochain » précède le jour.
- **« Sauf » lu par les règles** (« sauf », « ما عدا », « إلا », « ma 3ada », « ella ») : ce
  qui est dit avant (toute la grille si aucun jour, « toute la semaine », « كل نهار »), moins
  ce qui est dit après ; « préfère éviter » donne un évitement. Sans enseignant, sans
  « absent » ou « évite », ou s'il ne reste rien : une question.
- **Un choix est une question** (« lundi ou mardi », « او », « ولا », « walla ») : seul
  l'admin sait lequel. Mesuré : qwen3.5:4b proposait les deux jours (ou toute la semaine).
- **Le modèle ne nomme que ce que la phrase nomme.** Un changement dont l'enseignant ou la
  salle n'est pas reconnu dans la phrase est renvoyé une fois au modèle, puis devient
  `invalid_output`. Mesuré : sur une salutation (« 3aslema ») ou un poids, qwen3.5:4b
  inventait une indisponibilité de T1. De même, un créneau fermé ou ouvert, ou un poids,
  exige un mot de la phrase qui en parle (lexique `CLOSE`, `OPEN`, `WEIGHT_WORDS`) :
  qwen3.5:9b ouvrait lundi 8h30 pour « 3aslema » et fermait le dernier créneau pour « le poids
  des créneaux tardifs ». Conséquence assumée : un nom de famille arabe seul à
  trois consonnes (« حدوري ») n'est pas reconnu (il ressemble à des mots courants : « حاضر »)
  et le modèle ne peut plus le deviner : c'est une question. Un nom seul plus long l'est :
  « فرجولي » se compare par le squelette qui correspond (« frjl »), pas par sa forme sans le
  préfixe « ف ».
- Darija latine : 3, 7, 9… sont des lettres, sauf dans une heure : un chiffre suivi de h, de
  « : » ou d'un autre chiffre reste un chiffre (« ba3d 9h », « 3h », « 9:30 »).

### Évaluation
- `python -m nlp.eval` : 143 phrases écrites à la main avec leur sens, sur une instance
  synthétique. Juste = exactement les mêmes créneaux (« lundi » = ses quatre périodes), les
  mêmes salles et poids, les mêmes questions ; « pas de réponse » est compté à part de faux.
- Le score des règles (89/110 justes, 0 faux au départ ; 100/125 avec les verbes
  d'enseignement ; 129/143 avec les dates, « seulement », « sauf » et les choix) est
  enregistré dans
  `data/nlp/rules-score.json` et tenu par un test : il ne bouge que par un commit explicite.
- La CI n'appelle aucun modèle : fournisseur factice, et le transport réseau de httpx refuse
  toute requête pendant les tests. Le score d'Ollama ou de Groq se mesure à la main
  (`--provider ollama|groq`).

### Ollama
- Modèle configurable (`NLP_OLLAMA_MODEL`), défaut `qwen3.5:4b`. Mesuré le 2026-12-27
  (docs/benchmarks.md) : après les règles, il ne reçoit que 12 phrases sur 143 et donne le
  même résultat que `qwen3.5:9b` (0 sortie fausse), 2,5 fois plus vite. Il tient dans 6 Go de
  mémoire vidéo (3,2 Go) ; le 9b (6,5 Go) déborde en mémoire centrale, et Ollama 0.40 plante
  par moments en le chargeant (erreur CUDA, réponse 500). Température 0, raisonnement coupé
  (`think: false`), schéma JSON passé en `format`.

### Groq : conditions vérifiées le 2026-12-26
- **Entraînement** : contrat de services, §4.2 (modifié le 22 juin 2026) : « Groq is not
  permitted to use Inputs or Outputs for training or fine-tuning any AI Model Services or
  other models, unless explicitly granted permission or instructed by Customer ». Aucune
  distinction entre palier gratuit et payant.
  https://console.groq.com/docs/legal/services-agreement
- **Conservation** : par défaut, pas de conservation des requêtes d'inférence ; journaux
  gardés jusqu'à 30 jours pour le dépannage et les abus ; données aux États-Unis (GCP). Le
  « zero data retention » est annoncé pour tous sur la page, pour les « Eligible Customers »
  dans le contrat : à vérifier avant d'y compter. https://console.groq.com/docs/your-data
- **Limites** : la page publique donne, pour `openai/gpt-oss-20b`, 10 requêtes/min,
  100/jour, 8 000 jetons/min, 200 000/jour (peut-être les limites du plan Developer) ; les
  limites du palier gratuit se lisent dans la console (settings/limits). Assez pour un
  établissement qui tape quelques phrases par jour, pas pour un usage massif.
  https://console.groq.com/docs/rate-limits
- **Sortie structurée** : `json_schema` sur `openai/gpt-oss-20b` (choisi), `gpt-oss-120b`,
  `qwen/qwen3.8-27b`. Mode non strict (notre schéma a des champs facultatifs) : la réponse
  est contrôlée de toute façon. https://console.groq.com/docs/structured-outputs
- « Not for consumer use » (§1) : notre usage est professionnel. Politique de
  confidentialité du 12 nov. 2025, conditions d'utilisation du 15 oct. 2025 :
  https://groq.com/privacy-policy, https://groq.com/terms-of-use
- Jugé acceptable : rien n'entraîne de modèle et seuls des alias et des mots du lexique
  sortent. À revoir si les conditions changent.

### Interface
- Une zone « Écrire une contrainte » sur la page Enseignants (indisponibilités et créneaux à
  éviter, ajoutés aux enseignants) et dans chaque scénario (ses changements). Les règles
  répondent tout de suite ; un modèle répond par un job (file `nlp`), la page interroge son
  état. Sans modèle ni worker, la réponse le dit et renvoie au formulaire.
- **Carte de confirmation** : chaque changement en mots avec ses créneaux exacts
  (« Lundi 13:00–14:30, 14:45–16:15 »), et trois boutons : Valider, Corriger (la grille, le
  jour, la salle ou le poids), Refuser. Rien n'est enregistré avant que chaque changement
  soit décidé ; les décisions vont au journal.
- En arabe, noms et heures sont isolés (caractères d'isolement Unicode) : sinon l'ordre
  bidirectionnel inverse « 13:00–14:30 ».
- **Journal** (`nlp_interpretation`) : phrase, ce qui est sorti (alias et masques), fournisseur,
  réponse, décisions ; lisible par les admins de l'établissement, purgé après 180 jours
  (`NLP_JOURNAL_DAYS`).
- Paramètres : la case « Autoriser le modèle en ligne », décochée par défaut, grisée tant
  qu'aucun modèle en ligne n'est configuré.
- Captures : `docs/screenshots/d2-*` (darija latine sur la page Enseignants en français et en
  arabe, un scénario, le réglage).
