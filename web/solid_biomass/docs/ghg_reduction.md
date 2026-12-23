# Réduction des émissions de GES des lots de biomasse solide

Le service `solid_biomass.services.ghg_reduction.annotate_ghg_reduction(queryset, entity)`
ajoute deux annotations SQL : `ghg_reduction_heat` et `ghg_reduction_electricity`.
Il charge l'installation via `entity.energy_installation` au plus une fois pour
préparer des coefficients constants, puis laisse SQL calculer les pourcentages.
Le queryset n'est pas évalué ; ses filtres, son ordre et ses lignes sont conservés.

```python
from decimal import Decimal

from solid_biomass.services.ghg_reduction import annotate_ghg_reduction
from traceability.models import Action, Industry

lots = Action.objects.filter(industry=Industry.SOLID_BIOMASS, holder=entity)
lots = annotate_ghg_reduction(lots, entity)

# Filtrer et trier avant de prendre une page.
lots = lots.filter(ghg_reduction_heat__gte=Decimal("80"))
page = lots.order_by("-ghg_reduction_heat", "pk")[:25]

for lot in page:
    heat_percentage = lot.ghg_reduction_heat
    electricity_percentage = lot.ghg_reduction_electricity
```

Les résultats sont des `Decimal` en pourcentage, avec 12 décimales SQL pour
conserver un tri précis même si l'affichage arrondit à deux décimales. Pour la
chaleur seule, `ghg_reduction_electricity` vaut `None` ; pour l'électricité seule,
`ghg_reduction_heat` vaut `None`. La cogénération fournit les deux pourcentages.

Un résultat est `NULL` si l'installation, son type de production ou un paramètre
nécessaire manque ou est invalide. Un rendement nécessaire doit être strictement
positif et inférieur ou égal à 100 %. La température utile en cogénération doit
être strictement positive en °C.

Seules les `Action` racines, sans parent, de la filière biomasse solide et détenues
par l'entité fournie reçoivent un résultat. Les autres lignes sont conservées avec
des réductions `NULL`. Les annotations `total_emissions` ne sont pas nécessaires :
les postes du lot sont exprimés en gCO₂eq/MJ de combustible ; `ei`, propre à
l'hydrogène, est exclu.

Lors du branchement à l'API, appliquer cette annotation avant les filtres et la
pagination. `Action.annotate_actions(page)` recharge les instances depuis un
nouveau queryset : les annotations ajoutées au queryset initial doivent aussi
être conservées ou réappliquées lors de ce rechargement pour être sérialisées.

## Formules RED

Source : [directive (UE) 2018/2001 consolidée au 16 juillet 2024, annexe VI, partie B](https://eur-lex.europa.eu/legal-content/FR/TXT/PDF/?uri=CELEX%3A02018L2001-20240716#page=144).

- B.1.a : `E = eec + el + ep + etd + eu - esca - eccs - eccr`.
- B.1.d : chaleur seule `EC_h = E / η_h`, électricité seule `EC_el = E / η_el`.
  Les rendements stockés en pourcentage sont divisés par 100.
- Cogénération : `Ch = T / (T + 273,15)` avec `T` en °C (température utile),
  `D = η_el + Ch × η_h`, puis `EC_el = E / D` et `EC_h = E × Ch / D`.
  La température réelle est utilisée ; le service n'applique pas l'option
  réglementaire de 0,3546, réservée à certaines chaleurs exportées pour les bâtiments.
- B.3.b : `réduction (%) = 100 × (1 - EC / référence fossile)`.
- B.19 : référence chaleur 80 et référence électricité 183 gCO₂eq/MJ d'énergie produite.

Chaque résultat est calculé sous la forme `100 - coefficient × E`, les coefficients
étant calculés une seule fois en Python à partir des paramètres de l'installation.

Le paramètre nommé `heat_reference=Decimal("124")` est réservé à la substitution
physique directe du charbon démontrée. `electricity_reference=Decimal("212")`
est réservé aux régions ultrapériphériques. Ces situations ne sont pas déduites
de l'installation ; le contexte doit être vérifié par l'appelant. Des comparateurs
non prévus par la RED lèvent `ValueError`.

Aucun résultat n'est borné artificiellement à 0 ou 100 %. Le service ne modifie
ni le lot ni l'installation. Il ne vérifie pas les seuils minimaux de réduction
applicables à l'installation ni les autres critères de durabilité de l'article 29.
