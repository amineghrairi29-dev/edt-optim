# Polices des exports PDF

Polices SIL Open Font License 1.1 (licences `OFL-*.txt`), réduites à une seule écriture pour
que chaque caractère tombe sur la bonne police, quel que soit l'ordre de la pile CSS :

| Fichier | Source (google/fonts, `ofl/`) | Écriture | Usage |
| --- | --- | --- | --- |
| `Inter-Latin.ttf` | `inter/Inter[opsz,wght].ttf` | latin | texte |
| `ReemKufi-Latin.ttf` | `reemkufi/ReemKufi[wght].ttf` | latin | titres |
| `Cairo-Arabic.ttf` | `cairo/Cairo[slnt,wght].ttf` | arabe | texte |
| `Kufam-Arabic.ttf` | `kufam/Kufam[wght].ttf` | arabe | titres |
| `Poppins-Latin-{Regular,SemiBold,Bold}.ttf` | `poppins/Poppins-*.ttf` | latin | charte |
| `Tajawal-Arabic-{Regular,Medium,Bold}.ttf` | `tajawal/Tajawal-*.ttf` | arabe | charte |
| `Montserrat-Latin.ttf` | `montserrat/Montserrat[wght].ttf` | latin | charte |
| `Alexandria-Arabic.ttf` | `alexandria/Alexandria[wght].ttf` | arabe | charte |

Les quatre paires du catalogue de la charte (`app/branding/fonts.py`) : Inter / Cairo,
Reem Kufi / Kufam, Poppins / Tajawal, Montserrat / Alexandria. **Une police arabe n'entre au
catalogue qu'après le test d'extraction** (`tests/test_font_catalogue_pdf.py`) : le texte
arabe d'un PDF imprimé avec elle doit se relire tel quel. Noto Kufi Arabic échoue (11 mots
sur 12 illisibles à l'extraction) : elle reste dehors.

Les mêmes polices, en woff2, servent à l'interface web (`frontend/src/fonts/`), avec
`Inter-Latin.woff2` (taille optique fixée à 14 : `fontTools.varLib.instancer`) et
`ReemKufi-Latin.woff2`.

Régénérer (fonttools et brotli dans un venv à part, ils ne sont pas des dépendances du projet) :

```
pip install fonttools brotli
set AR=U+0020-002F,U+003A-0040,U+005B-0060,U+007B-007E,U+00A0,U+00AB,U+00BB,U+00B7,U+0600-06FF,U+0750-077F,U+0870-08FF,U+FB50-FDFF,U+FE70-FEFF,U+200B-200F,U+2010-2015,U+2026,U+2066-2069,U+25CC
set LA=U+0000-024F,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2190-2193,U+2212,U+2215,U+FEFF,U+FFFD
set OPTS=--layout-features=* --name-IDs=* --name-legacy --name-languages=* --notdef-outline --no-hinting --desubroutinize
pyftsubset Kufam[wght].ttf --unicodes=%AR% %OPTS% --output-file=Kufam-Arabic.ttf
pyftsubset Cairo[slnt,wght].ttf --unicodes=%AR% %OPTS% --output-file=Cairo-Arabic.ttf
pyftsubset Inter[opsz,wght].ttf --unicodes=%LA% %OPTS% --output-file=Inter-Latin.ttf
pyftsubset ReemKufi[wght].ttf --unicodes=%LA% %OPTS% --output-file=ReemKufi-Latin.ttf
rem charte : Poppins-*, Montserrat[wght] avec %LA% ; Tajawal-*, Alexandria[wght] avec %AR%
rem woff2 de l'interface : mêmes commandes avec --flavor=woff2
```

Les polices arabes gardent aussi l'espace et la ponctuation (sans lettres ni chiffres
latins) : sans eux, une espace au milieu d'un texte arabe s'imprimait comme un glyphe
manquant (petite barre).

`--layout-features=*` garde toutes les tables de mise en forme (liaisons de l'arabe).
