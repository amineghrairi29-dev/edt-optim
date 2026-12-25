# Design — EDT-Optim « Zellige »

Référence visuelle unique du produit. Toute interface, tout export et toute animation en découlent.
Maquette de référence : artboard « 4 · Zellige nuit » du canvas de design.

## 1. L'idée
Un emploi du temps est une grille ; chaque séance est un carreau. Le solveur pose les carreaux,
puis les déplace à chaque meilleure solution, jusqu'à la mosaïque finale.
Tout le design sert cette image : grille, carreaux, motif losange, couleurs de la céramique tunisienne.

## 2. Couleurs (tokens)

### Thème nuit (application, par défaut)
| Token | Valeur | Usage |
| --- | --- | --- |
| `bg` | `#071A3D` | fond de l'application |
| `surface` | `#0E2550` | panneaux, bandeaux (pause déjeuner), cartes |
| `surface-2` | `#16325F` | survol, pistes de progression, bordures fortes |
| `border` | `#24447A` | contours, créneaux vides (pointillés) |
| `text` | `#F4ECD8` | texte principal |
| `text-muted` | `#9FB3D9` | libellés, heures, métadonnées |
| `accent` | `#F2B705` (safran) | action principale, score, badge « Optimal », focus |
| `accent-ink` | `#1A1406` | texte sur `accent` |
| `success` | `#4ADE80` | validations réussies |
| `danger` | `#FF6B6B` | erreurs, suppression |

### Thème jour (exports PDF, impression, pages publiques)
Fond `#FFF8EC`, texte `#0A2A66`, texte secondaire `#5B4A2E`, bordure `#E2CFA6`, accent `#BE3A00`,
danger `#AA3400` (texte blanc sur l'accent). Chaque token passe AA (4,5:1) sur les fonds de son
thème, impression comprise : test `test_every_default_token_is_aa_on_its_backgrounds`. Référence : artboard « 1 · Mosaïque tunisienne ».

### Carreaux (couleur par matière)
**Stable** : la couleur d'une matière est enregistrée (côté interface, jamais dans l'`Instance` du
solveur). Elle est donnée une fois, à la création de la matière ou à son import (JSON ou Excel),
puis ne change plus jamais toute seule : ajouter, supprimer ou renommer une autre matière ne la
touche pas. Seul l'utilisateur la change.
- **Couleur donnée** : la première couleur du tableau ci-dessous qu'aucune matière actuelle de
  l'établissement n'utilise ; au-delà de dix matières, la moins utilisée (la première du tableau
  à égalité). Une matière supprimée libère sa couleur.
- **Choix manuel** : écran Matières, colonne « Couleur » : les dix couleurs, chacune avec les
  matières qui l'utilisent déjà (« déjà utilisée : Français ») ou « libre ». Partager une couleur
  est permis.
- **Partout la même** : écran Emploi du temps, écrans de saisie, PDF et Excel lisent la couleur
  enregistrée. Une seule règle de complétion (`frontend/src/lib/tiles.ts`,
  `backend/app/export/tiles.py`), vérifiée des deux côtés sur les mêmes vecteurs
  (`data/tile-vectors.json`).
Le nom de la matière est toujours écrit sur le carreau : la couleur aide, elle ne suffit jamais.
Chaque couleur a son encre ; contraste texte ≥ 4.5:1 vérifié par un test (`frontend/src/lib/tiles.test.ts`).

| Nom | Fond | Encre |
| --- | --- | --- |
| Cobalt | `#2F6AFF` | `#FFFFFF` |
| Terre cuite | `#F06A3B` | `#1A0A04` |
| Ciel | `#8EC5FF` | `#061A33` |
| Safran | `#F2B705` | `#1A1406` |
| Turquoise | `#14B8A6` | `#032620` |
| Mauve | `#C084FC` | `#1F0733` |
| Rose | `#FF7AA8` | `#2A0614` |
| Olive | `#9BD15A` | `#102006` |
| Sable | `#E9D3A6` | `#2B1E05` |
| Ardoise | `#B8C4D9` | `#0B1730` |

## 3. Typographie
| Rôle | Latin | Arabe |
| --- | --- | --- |
| Titres (500/700) | **Reem Kufi** | **Kufam** |
| Texte (400–700) | **Inter** | **Cairo** |

- Tailles des titres : 40 / 28 / 20 / 16. Texte : 15 (corps), 13 (secondaire), 12 (libellés en
  capitales, interlettrage 0.12em).
- Chiffres du score : Reem Kufi 700, 44 px, couleur `accent`. Les chiffres restent latins en arabe.
- Mêmes polices à l'écran et sur papier (exports PDF). Chaque fichier ne couvre qu'une écriture
  (polices arabes réduites aux caractères arabes, `unicode-range` côté web) : un texte mêlant
  français et arabe prend la bonne police pour chaque caractère, quel que soit l'ordre de la pile.
- **Pourquoi Kufam et Cairo** (et plus Reem Kufi ni Noto Kufi Arabic pour l'arabe) : dans un PDF,
  Reem Kufi et Noto Kufi Arabic dessinent une lettre en deux glyphes (squelette + points) partagés
  entre plusieurs lettres. Le texte extrait du PDF (copier-coller, recherche, lecteurs d'écran)
  devenait faux : `قاعة` → `تاعت`, `الرياضيات` → `الرياصنيات`. Kufam (titres, coufique) et Cairo
  (texte, d'inspiration coufique) ont un glyphe par lettre : texte extrait exact, vérifié par test.

## 4. Formes et espacement
- Grille de 8 px. Marges de page 32 px. Espacement entre carreaux 8 px.
- Rayons : 6 px (carreaux, boutons, champs), 8 px (panneaux), 999 px (pastilles).
- Motif signature : losange (carré tourné à 45°), en coin des carreaux et dans les bandeaux. Jamais plus d'un motif par élément.
- Logo : 4 carreaux 2×2 (cobalt, safran, terre cuite, turquoise).
- Pas de dégradés décoratifs, pas d'emoji, pas de cartes à bordure gauche colorée.

## 5. Composants
- **Bouton principal** : fond `accent`, texte `accent-ink`, 46 px de haut, icône à gauche.
- **Bouton secondaire** : contour `border`, texte `text`. **Danger** : contour et texte `danger`.
- **Carreau de séance** : couleur de la matière, titre 15/700, enseignant à gauche, salle à droite en gras ; séance double = hauteur de 2 créneaux + 1 espace.
- **Créneau vide** : contour pointillé 1 px `border`.
- **Bandeau pause** : `surface`, texte capitales 11.5 px `text-muted`.
- **Pastille de statut** : `accent` pour Optimal, `surface-2` pour En cours, `danger` pour Échec.
- **Tableaux** (enseignants, salles…) : lignes sur `surface`, survol `surface-2`, ligne en erreur surlignée en `danger` à 15 %.
- **Champs** : fond `bg`, contour `border`, focus anneau 2 px `accent`.

## 6. Animation (règles)
L'animation montre ce que fait le solveur, elle ne décore pas.

| Moment | Effet | Durée / courbe |
| --- | --- | --- |
| Première solution | chaque carreau se retourne en se posant (rotateX -85° → 0, léger rebond), dans l'ordre d'arrivée | 500 ms, ease-out, décalage 40–110 ms entre carreaux |
| Meilleure solution | les carreaux qui changent de place glissent vers leur nouvelle case ; contour blanc 3 px pendant le déplacement | 700 ms, `cubic-bezier(.22,1,.36,1)` |
| Score | nouvelle valeur à chaque solution (pas de compteur inventé) | instantané |
| Fin optimale | badge « Optimal » : scale 0.4 → 1.15 → 1, puis 2 halos | 500 ms + 2 × 1.6 s |
| Navigation, panneaux | fondu + translation 8 px | 200 ms, ease-out |

- Les positions animées viennent **uniquement** des événements SSE réels (`progress.assignments`).
- `prefers-reduced-motion: reduce` : aucune animation, les carreaux apparaissent directement à leur place.
- Implémentation : Framer Motion (`layout` pour les glissements, `AnimatePresence` pour l'apparition).

## 7. Accessibilité
- Contraste texte ≥ 4.5:1 (≥ 3:1 au-delà de 24 px), y compris les libellés `text-muted`.
- Vrais `<button>`, `<a>`, `<input>` + `<label>` ; focus visible (anneau `accent`) partout.
- Couleur jamais seule porteuse d'information : chaque carreau porte le nom de la matière.
- Interface en arabe : `dir="rtl"`, grille des jours inversée, mêmes tokens.
