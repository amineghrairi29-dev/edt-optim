# Export des groupes depuis CRESUS : format demandé

Ce document décrit le fichier que nous aimerions recevoir depuis CRESUS pour préparer les
emplois du temps dans EDT-Optim. Il s'adresse au service informatique ou à la scolarité.
Nous n'avons encore vu aucun export réel : si CRESUS produit un autre format, un exemple de
ce format nous suffit pour l'adapter.

## Ce dont nous avons besoin

La liste des **groupes** d'un semestre : leur diplôme, niveau et filière, leur effectif, et
leurs sous-groupes de TP quand il y en a. EDT-Optim en déduit les sections (groupes qui
suivent les cours magistraux ensemble) et le propose à l'administration, qui valide.

**Aucune donnée personnelle** : pas de nom d'étudiant, de numéro d'inscription ni de date de
naissance. Seuls les effectifs nous servent.

## Règles du fichier

- Excel (`.xlsx`) ou CSV encodé en UTF-8 (séparateur `;`).
- Une première ligne d'en-têtes, avec les noms de colonnes ci-dessous ; l'ordre des colonnes
  n'a pas d'importance.
- **Un fichier par semestre.**
- Une ligne par groupe ; un groupe divisé en sous-groupes de TP a une ligne par sous-groupe.
- Les **codes** doivent rester les mêmes d'un export à l'autre : c'est par eux que nous
  reconnaissons un groupe. Les libellés peuvent changer.

## Fichier « groupes » (obligatoire)

| Colonne | Contenu | Exemple | Obligatoire |
|---|---|---|---|
| `annee_universitaire` | Année universitaire | `2026-2027` | oui |
| `semestre` | Semestre | `S1` | oui |
| `code_diplome` | Code du diplôme | `LFIN` | oui |
| `libelle_diplome` | Libellé du diplôme | `Licence en finance` | oui |
| `niveau` | Année d'étude dans le diplôme | `1` | oui |
| `code_filiere` | Code de la filière | `FIN` | oui |
| `libelle_filiere` | Libellé de la filière | `Finance` | oui |
| `parcours` | Parcours ou option, s'il y en a | `Banque` | non |
| `code_groupe` | Code du groupe | `FIN1-21` | oui |
| `libelle_groupe` | Nom du groupe tel qu'affiché | `1 Fin 21` | oui |
| `effectif` | Nombre d'étudiants du groupe | `32` | oui |
| `code_sous_groupe` | Sous-groupe de TP, s'il y en a | `A` | non |
| `effectif_sous_groupe` | Nombre d'étudiants du sous-groupe | `16` | si sous-groupe |

Si CRESUS connaît les sections (groupes qui ont leurs cours magistraux ensemble), une colonne
`code_section` en plus nous évite de les deviner.

## Fichier « matières » (facultatif)

Utile si CRESUS connaît le programme de chaque filière ; sinon l'administration le saisit.

| Colonne | Contenu | Exemple |
|---|---|---|
| `code_matiere` | Code de la matière | `ECO101` |
| `libelle_matiere` | Libellé | `Microéconomie` |
| `code_filiere`, `niveau`, `semestre` | Où la matière est enseignée | `FIN`, `1`, `S1` |
| `volume_cours` | Heures de cours magistral sur le semestre | `42` |
| `volume_td` | Heures de TD | `21` |
| `volume_tp` | Heures de TP | `0` |

## Exemple (10 lignes, données fictives)

```csv
annee_universitaire;semestre;code_diplome;libelle_diplome;niveau;code_filiere;libelle_filiere;parcours;code_groupe;libelle_groupe;effectif;code_sous_groupe;effectif_sous_groupe
2026-2027;S1;LFIN;Licence en finance;1;FIN;Finance;;FIN1-21;1 Fin 21;32;;
2026-2027;S1;LFIN;Licence en finance;1;FIN;Finance;;FIN1-22;1 Fin 22;30;;
2026-2027;S1;LFIN;Licence en finance;1;FIN;Finance;;FIN1-23;1 Fin 23;31;A;16
2026-2027;S1;LFIN;Licence en finance;1;FIN;Finance;;FIN1-23;1 Fin 23;31;B;15
2026-2027;S1;LFIN;Licence en finance;3;FIN;Finance;Banque;FIN3-1;3 Fin 1;28;;
2026-2027;S1;LFIN;Licence en finance;3;FIN;Finance;Banque;FIN3-2;3 Fin 2;27;;
2026-2027;S1;LLOG;Licence en logistique;2;LOG;Logistique;;LOG2-1;2 Logi 1;34;;
2026-2027;S1;LLOG;Licence en logistique;2;LOG;Logistique;;LOG2-2;2 Logi 2;33;;
2026-2027;S1;LINF;Licence en informatique de gestion;1;INF;Informatique de gestion;;INF1-11;1 Info 11;30;A;15
2026-2027;S1;LINF;Licence en informatique de gestion;1;INF;Informatique de gestion;;INF1-11;1 Info 11;30;B;15
```

## Questions pour l'établissement

1. CRESUS peut-il produire ce fichier, ou un export proche ? Un exemple anonymisé de l'export
   existant nous suffit.
2. Les codes de groupe restent-ils les mêmes d'un semestre à l'autre ?
3. CRESUS connaît-il les sections, ou seulement les groupes ?
4. L'export peut-il être refait en cours de semestre (groupe ajouté, effectifs changés) ?
