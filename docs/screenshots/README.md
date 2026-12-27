# Captures d'écran

Générées par `frontend/screenshots/docs.shots.ts` (`npm run screenshots` dans `frontend/`,
venv du backend actif, PostgreSQL et Redis lancés). Le script reprend les serveurs, la base de
test et le compte des tests e2e, et utilise seulement les jeux synthétiques
`data/samples/mini-nested.json` et `data/samples/s.json` (en-tête du README) : aucune donnée
réelle. Les noms de fichiers ne changent pas d'une génération à l'autre. Les PNG
sont réduits à une palette de 256 couleurs (`frontend/screenshots/compress.py`).

Les dates suivent le jour de la génération. Le semestre commence deux semaines plus tôt, et la
semaine dernière est une semaine de vacances. Le jeton du lien public est remplacé par un
exemple sur la capture ; le QR code, lui, encode le jeton de test (base e2e, `localhost`).

Les captures `c4-*` montrent la charte prête « Océan » avec un logo synthétique (trois carrés
de couleur, sans texte, généré par `frontend/e2e/helpers/png.ts`) ; la charte par défaut est
rétablie ensuite, et les captures `c1-*` et `c2-*` gardent les couleurs Zellige.

| Fichier | Contenu |
|---|---|
| `c1-versions-{fr,ar}.png` | Page Versions : v2 publiée, v1 archivée, dates du semestre |
| `c1-publish-dialog-{fr,ar}.png` | Dialogue Publier de la v2 : une séance déplacée, par groupe |
| `c1-changes-{fr,ar}.png` | Page Changements de la v2 par rapport à la v1 |
| `c2-public-{fr,ar}.png` | Page publique d'un groupe sur téléphone : « Ce qui a changé », semaine B |
| `c2-public-changes-{fr,ar}.png` | Bloc « Ce qui a changé » de la page publique |
| `c2-public-holiday-{fr,ar}.png` | Page publique pendant une semaine de vacances, avec la date de reprise |
| `c2-settings-public-access-{fr,ar}.png` | Panneau Accès public des Paramètres : lien et QR code |
| `c4-settings-charter-{fr,ar}.png` | Panneau Charte : chartes prêtes, couleurs, polices, aperçu par thème, corrections de contraste, logo |
| `c4-admin-ocean-{fr,ar}.png` | Écran Emploi du temps avec la charte Océan et le logo à côté du nom |
| `c4-public-ocean-{fr,ar}.png` | Page publique d'un groupe sur téléphone avec la charte Océan (thème jour) |
| `readme-timetable-fr.png` | En-tête du README : écran Emploi du temps, charte Zellige, jeu `data/samples/s.json` (noms synthétiques) |
| `readme-generation-fr.gif` | La même génération animée : grille vide, tuiles qui se placent, badge vérifié. Images assemblées par `frontend/screenshots/gif.py` (720 px, une image au plus toutes les 150 ms, 128 couleurs) |
