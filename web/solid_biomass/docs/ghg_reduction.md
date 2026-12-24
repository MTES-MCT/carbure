# Réduction des émissions de GES de la biomasse solide

La réduction des émissions compare les émissions liées à l'énergie produite à
partir d'un lot de biomasse solide à celles d'une énergie fossile de référence.
Le calcul suit l'[annexe VI, partie B, de la directive (UE) 2018/2001](https://eur-lex.europa.eu/legal-content/FR/TXT/PDF/?uri=CELEX%3A02018L2001-20240716#page=144).

## 1. Émissions du combustible

Les émissions du lot `E`, en gCO₂eq/MJ de combustible, sont calculées ainsi :

```text
E = eec + el + ep + etd + eu - esca - eccs - eccr
```

- `eec` : émissions liées à l'extraction ou à la culture des matières premières ;
- `el` : émissions annualisées dues aux changements d'affectation des sols ;
- `ep` : émissions liées à la transformation ;
- `etd` : émissions liées au transport et à la distribution ;
- `eu` : émissions liées à l'utilisation du combustible ;
- `esca` : réduction due à l'accumulation de carbone dans les sols grâce à une meilleure gestion agricole ;
- `eccs` : réduction due au captage et au stockage géologique du carbone ;
- `eccr` : réduction due au captage et à la substitution du carbone.

## 2. Émissions de l'énergie produite

Les émissions du combustible sont rapportées à l'énergie produite en tenant compte des caractéristiques de l'installation énergétique définie par le site de chaque action. Les rendements ci-dessous sont exprimés en fractions : par exemple, un rendement de 80 % vaut `0,80`.

Pour une production de **chaleur seule**, avec le rendement thermique `ηh` :

```text
Émissions de la chaleur = E / ηh
```

Pour une production d'**électricité seule**, avec le rendement électrique `ηel` :

```text
Émissions de l'électricité = E / ηel
```

Pour la **cogénération**, les émissions sont réparties entre la chaleur et
l'électricité en fonction des deux rendements et de la température utile `T`,
en °C :

```text
Ch = T / (T + 273,15)
D = ηel + Ch × ηh
Émissions de la chaleur = E × Ch / D
Émissions de l'électricité = E / D
```

La température utile réelle est utilisée dans ce calcul.

Les émissions obtenues sont exprimées en gCO₂eq/MJ de chaleur ou d'électricité
produite.

## 3. Comparaison à l'énergie fossile

Pour chaque type d'énergie produite, la réduction est :

```text
Réduction (%) = 100 × (1 - émissions de l'énergie produite / référence fossile)
```

Les références fossiles habituelles sont de **80 gCO₂eq/MJ pour la chaleur** et
de **183 gCO₂eq/MJ pour l'électricité**. La directive prévoit aussi une référence
de 124 pour la substitution physique directe démontrée du charbon et de 212 pour
l'électricité dans les régions ultrapériphériques.

Par exemple, pour une production de chaleur seule, un lot émettant
10 gCO₂eq/MJ de combustible et une installation ayant un rendement thermique
de 80 % donnent :

```text
Émissions de la chaleur = 10 / 0,80 = 12,5 gCO₂eq/MJ
Réduction = 100 × (1 - 12,5 / 80) = 84,375 %
```

La cogénération donne une réduction pour la chaleur et une autre pour
l'électricité. Une réduction peut être négative si les émissions dépassent la
référence fossile. Son calcul ne détermine pas à lui seul si l'installation
respecte les seuils réglementaires ou les autres critères de durabilité.
