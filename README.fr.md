# EDT-Optim

[English](README.md) · **Français**

Des emplois du temps universitaires et de centres de formation sans aucun conflit, calculés
par un solveur de contraintes (OR-Tools CP-SAT), puis ajustés à la main et publiés sur le
téléphone des étudiants.

[![CI](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/ci.yml/badge.svg)](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/ci.yml)
[![Nightly](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/nightly.yml/badge.svg)](https://github.com/amineghrairi29-dev/edt-optim/actions/workflows/nightly.yml)

![L'emploi du temps d'un groupe, généré : 0 conflit, vérifié](docs/screenshots/readme-timetable-fr.png)

![La génération : les tuiles se placent au fil des meilleures solutions du solveur](docs/screenshots/readme-generation-fr.gif)

<table>
  <tr>
    <td width="22%"><img src="docs/screenshots/c2-public-fr.png" alt="L'emploi du temps d'un groupe sur le téléphone d'un étudiant, en français"></td>
    <td width="22%"><img src="docs/screenshots/c2-public-ar.png" alt="La même page en arabe, de droite à gauche"></td>
    <td>
      <img src="docs/screenshots/c1-publish-dialog-fr.png" alt="Publication d'une révision : les séances qui changent, groupe par groupe">
      <img src="docs/screenshots/d1-scenario-comparison-fr.png" alt="Un scénario comparé à l'emploi du temps actuel">
    </td>
  </tr>
  <tr>
    <td colspan="2">Vue étudiant sur téléphone, en français et en arabe</td>
    <td>Publication d'une révision avec ses changements · un scénario comparé à l'emploi du temps actuel</td>
  </tr>
  <tr>
    <td colspan="3"><img src="docs/screenshots/d2-sentence-teacher-fr.png" alt="Une phrase en darija tunisienne traduite en changements que l'administration confirme"></td>
  </tr>
  <tr>
    <td colspan="3">Une phrase en darija tunisienne (lettres latines) lue comme des changements que l'administration confirme ou refuse</td>
  </tr>
</table>

## Le problème

Un emploi du temps doit placer chaque séance sans qu'aucun enseignant, aucune salle ni aucun
groupe soit à deux endroits à la fois, en respectant les disponibilités, la taille et
l'équipement des salles, et la forme de la semaine de chaque étudiant. C'est un problème
combinatoire difficile. À la main, dans un tableur, il est long à construire, chaque
changement tardif oblige à tout revérifier à l'œil, et les erreurs apparaissent après la
publication : des trous dans les journées des étudiants, des salles prises deux fois.

## Résultats sur des données réelles anonymisées

L'emploi du temps publié d'un établissement universitaire tunisien (85 groupes,
185 enseignants, 907 séances), relu depuis son PDF, puis recalculé avec les mêmes séances.

| Par semaine | EDT actuel | Généré (moyenne sur 3 graines) |
|---|---|---|
| Étudiants avec au moins un trou dans la semaine | 92 % | 0 % |
| Trous par étudiant | 2,98 | 0,00 |
| Jours de présence par enseignant | 2,07 | 1,72 |
| Périodes en créneau tardif (16h30–18h) | 54 | 33,8 |
| Périodes le samedi | 81 | 28,3 |
| dont samedi après-midi | 0 | 0 |

- Chaque emploi du temps généré a **0 conflit, vérifié par un vérificateur indépendant**.
- Calcul de 10 minutes, 8 workers ; les trois graines donnent les mêmes conclusions
  (étendues dans [docs/benchmarks.md](docs/benchmarks.md)).
- Limites de la comparaison : 54 séances (5,6 %) hors de la grille de six créneaux, ou
  suivies par une partie de section ou par plusieurs sections, sont exclues des deux emplois
  du temps, et les indisponibilités des enseignants, que le PDF ne montre pas, ne sont pas
  modélisées. Les données et la table des pseudonymes restent hors de ce dépôt.

## Les contraintes en langage courant

L'administration peut écrire une contrainte comme elle la dirait, en français, en arabe ou
en darija tunisienne (lettres arabes ou latines) : « Enseignant Maths ma yjich nhar el thnin
ba3d 13h » (pas disponible le lundi après 13h). La phrase devient des changements typés,
affichés sur une carte ; l'administration confirme chacun, et seulement alors le solveur
calcule un nouvel emploi du temps.

**Le LLM traduit, le solveur décide.** Des règles déterministes lisent la phrase d'abord ; un
LLM local (Ollama) ne reçoit que ce que les règles laissent. Sa sortie est validée par un
schéma, et tout changement qui cite un identifiant ou un type de changement absent de la
phrase est refusé. En cas de doute, le système pose une question au lieu d'affirmer un
changement.

Jeu d'évaluation de 143 phrases (55 en français, 28 en arabe, 23 en darija en lettres
arabes, 37 en lettres latines), GPU portable RTX 4050 de 6 Go :

| | Règles + qwen3.5:4b | Règles + qwen3.5:9b | qwen3.5:4b seul |
|---|---|---|---|
| Exact | 133 / 143 | 132 / 143 | 57 / 143 |
| Changements faux affirmés | **0** | **0** | 53 |
| Questions à l'administration à la place | 10 | 6 | 33 |
| Latence par appel du modèle, moyenne | 7,4 s | 18,6 s | 5,5 s |

## Fonctionnalités

- Saisie des enseignants, salles, sections, groupes, sous-groupes, matières et cours ; import
  depuis Excel (avec rapprochement des noms de groupes) et depuis JSON.
- Génération en tâche de fond : progression en direct dans le navigateur, tuiles placées au
  fil des meilleures solutions, score de qualité détaillé.
- Modifications à la main par un dialogue : déplacer une séance, changer sa salle ou son
  enseignant. Chaque modification est contrôlée (conflits) et son effet sur le score est
  affiché avant d'être acceptée.
- Versions par semestre : brouillons, publication avec la liste des changements par groupe,
  semaines de vacances, séances par quinzaine (semaine A / semaine B).
- Une page publique par groupe pour téléphone, par lien ou QR code, en français et en arabe.
- Scénarios : essayer un changement (fermer un jour, retirer une salle) sur une copie, le
  comparer à l'emploi du temps actuel, obtenir un diagnostic s'il n'a pas de solution.
- Contraintes en langage courant (ci-dessus).
- Exports PDF (A4 paysage, français et arabe) et Excel.
- Tableau de bord des charges des enseignants et de l'occupation des salles.
- La charte de l'établissement : couleurs, polices, logo, avec corrections de contraste.
- Plusieurs établissements par compte, rôles administrateur et lecteur, invitations.

## Architecture

```mermaid
flowchart LR
  B["Navigateur<br/>Next.js"] -->|REST| A["FastAPI"]
  A -->|SSE : progression| B
  A --> P[("PostgreSQL")]
  A -->|tâches| R[("Redis")]
  R --> W["Worker Celery"]
  W --> S["Solveur CP-SAT<br/>+ vérificateur indépendant"]
  W -->|progression| R
  W --> P
  W -.->|phrases| O["Ollama, LLM local<br/>(Groq si autorisé)"]
  R --> E["Conteneur exporter<br/>WeasyPrint, openpyxl"]
```

- **Seul le solveur produit un emploi du temps.** Les contraintes dures (aucun conflit
  d'enseignant, de salle ou de groupe) sont garanties par le modèle, jamais corrigées après
  coup.
- **Chaque résultat passe par un vérificateur indépendant**, qui recompte les conflits hors
  du solveur.
- **Rien n'est calculé dans une requête HTTP** : l'API crée une tâche, un worker l'exécute.
- `backend/solver/` ne dépend ni de FastAPI ni de la base : des objets Python en entrée et en
  sortie, testé seul.

| Dossier | Contenu |
|---|---|
| `backend/solver/` | Modèle CP-SAT, contraintes, score de qualité, vérificateur, ligne de commande |
| `backend/app/` | FastAPI, SQLAlchemy et Alembic, exports PDF et Excel |
| `backend/worker/` | Tâches Celery : calcul, exports, phrases |
| `backend/nlp/` | Règles, lexique et fournisseurs de LLM des contraintes en langage courant |
| `frontend/` | Interface Next.js, en français et en arabe (de droite à gauche) |
| `data/samples/` | Jeux de données synthétiques |
| `docs/` | Décisions, benchmarks, design, captures |

## Qualité

- 1 277 tests backend (pytest), 224 tests frontend (Vitest) et 15 scénarios de bout en bout
  (Playwright) sur une vraie API, un worker et un build de production.
- CI à chaque push : formatage, ruff, mypy, migrations, types de l'API générés à jour, tests,
  build, bout en bout. Un passage de nuit ajoute les tests lourds.
- Aucune relance, en CI aussi : un test qui passe au deuxième essai est un test instable, et
  sa cause est corrigée.
- Garde-fou des données privées : les données réelles restent dans un dossier ignoré par git,
  sous des pseudonymes stables ; un test échoue si un fichier de données réelles, ou de
  l'écriture arabe hors d'une liste autorisée, entre dans les fichiers suivis.

## Démarrage rapide

Windows, avec Docker, Python 3.14 et Node 24 :

```powershell
copy .env.example .env
cd backend; python -m venv .venv; .venv\Scripts\activate; pip install -e ".[dev]"; cd ..
cd frontend; npm ci; cd ..
.\dev.ps1    # PostgreSQL, Redis et l'exporter dans Docker, puis l'API, le worker et le frontend
cd backend; python -m app.cli create-user --email admin@example.com --name "Admin" --superadmin
```

Puis ouvrir http://localhost:3000. Sans le script : `docker compose up -d --wait --build`,
puis les commandes de l'API, du worker et du frontend. Toutes les commandes (tests,
contrôles, benchmarks, solveur en ligne de commande) sont dans
[CLAUDE.md](CLAUDE.md#commandes).

## Stack

- Solveur : Python 3.14, Google OR-Tools (CP-SAT)
- Backend : FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL
- Tâches : Celery et Redis, progression vers le navigateur en server-sent events
- Exports : WeasyPrint et Jinja2 (PDF), openpyxl (Excel)
- Frontend : Next.js, TypeScript, Tailwind, shadcn/ui, Framer Motion, next-intl
- Langage : Ollama (local), Groq (facultatif), sorties validées par Pydantic
- Qualité : pytest, ruff, mypy, Vitest, Playwright, Docker Compose, GitHub Actions

Décisions techniques : [docs/decisions.md](docs/decisions.md) · mesures :
[docs/benchmarks.md](docs/benchmarks.md).

## Licence

Tous droits réservés. Le code est publié pour être lu ; il ne peut pas être utilisé, copié ni
redistribué sans autorisation. Voir [LICENSE](LICENSE).
