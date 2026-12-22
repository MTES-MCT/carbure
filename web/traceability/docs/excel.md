# Import Excel des actions

Un serializer DRF définit les colonnes du template, les données à lire, leur validation et la création des actions.

## Des champs préconfigurés avec `partial`

Les champs partagés sont disponibles dans `traceability.serializers.excel`. Ils regroupent les règles de validation et les métadonnées Excel. Par exemple :

```python
from decimal import Decimal
from functools import partial

from core.excel import ExcelColor
from traceability.serializers.fields import LookupSlugRelatedField, TruncatingDecimalField

MaterialField = partial(
    LookupSlugRelatedField,
    lookup="material",
    slug_field="name",
    label="Matière",
    help_text="Liste de choix",
    error_messages={"does_not_exist": "Matière inconnue"},
    style={"background": ExcelColor.BLUE},
)

QuantityField = partial(
    TruncatingDecimalField,
    max_digits=13,
    decimal_places=3,
    min_value=Decimal("0.001"),
    label="Quantité",
    help_text="Chiffre strictement supérieur à 0",
    style={"background": ExcelColor.GREEN},
)
```

Pour adapter un champ à une filière, définir un nouveau constructeur à côté du serializer :

```python
from traceability.serializers.excel import MaterialField, QuantityField

BiomassMaterialField = partial(MaterialField, label="Combustible")
DeliveredQuantityField = partial(QuantityField, label="Quantité livrée (kg)")
```

Les arguments peuvent surcharger `label`, `help_text`, `required`, `style`, etc. Un dictionnaire fourni en surcharge remplace celui par défaut.

| Métadonnée | Utilisation dans Excel |
| --- | --- |
| `label` | En-tête unique de la colonne |
| `help_text` | Ligne d'aide sous les en-têtes |
| `style["background"]` | Couleur : `ExcelColor.BLUE`, `ORANGE` ou `GREEN` |
| `choices` | Liste déroulante (`LabelChoiceField` utilise les libellés) |
| `slug_field` et queryset d'une relation | Liste déroulante des valeurs de référence |

`LookupSlugRelatedField(lookup="material", slug_field="name")` utilise les matières fournies par `context["handler"].lookups.material(context.get("entity"))`.

## Le serializer compose l'import

Hériter de `ActionExcelImportSerializer` et de sa `Meta`. Les champs partagés sont déjà déclarés : `pos_id`, `material`, `certificate`, `site`, `quantity`, dates, transport et émissions.

```python
from datetime import date

from traceability.handlers.action import ActionIndustryHandler
from traceability.models import Action, ActionStatus
from traceability.serializers.excel import (
    ActionExcelImportSerializer,
    DeliveryYearField,
)


class SolidBiomassImportSerializer(ActionExcelImportSerializer):
    material = BiomassMaterialField()
    quantity = DeliveredQuantityField()
    delivery_year = DeliveryYearField()

    class Meta(ActionExcelImportSerializer.Meta):
        template_title = "Biomasse solide"
        initial_status = ActionStatus.PENDING
        # Sélection et ordre des colonnes du template.
        fields = [
            "pos_id", "material", "certificate", "site",
            "quantity", "delivery_year", "eec", "etd",
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs["working_date"] = date(attrs.pop("delivery_year"), 12, 31)
        attrs["type"] = Action.CONSUME
        return attrs
```

Les champs hors modèle, comme `delivery_year`, permettent de valider des données propres au fichier. Les calculs et les règles entre colonnes s'écrivent dans `validate()`, avec accès à `self.context`.

`Meta.initial_status` fixe le statut de toutes les actions importées ; `validate()` fournit leur `type`. Ces valeurs n'ajoutent pas de colonnes au template.

Chaque filière place son serializer et ses constructeurs dans un module dédié, puis le référence dans son handler :

```python
class SolidBiomassHandler(ActionIndustryHandler):
    excel_import_serializer_class = SolidBiomassImportSerializer
```

Voir l'exemple [H2](../../h2/serializers/action_excel_import.py) pour les champs de transport conditionnels et le calcul de `etd` à partir de `etd1` et `etd2`.

## Générer le template

```python
from traceability.services.excel_template import generate_template

context = {"handler": handler, "entity": entity}
definition = handler.excel_import_serializer_class(context=context)
template = generate_template(definition.excel_fields, definition.template_title)
```

Le template reprend les colonnes du serializer et le titre défini dans `Meta.template_title`.

## Lire le fichier

```python
from traceability.services.excel_parser import parse_file

rows = parse_file(file, definition.excel_fields, definition.template_title)
```

`rows` est une liste de dictionnaires utilisant les noms des champs du serializer, prête à être validée.

## Valider et créer les actions

```python
from django.db import transaction

serializer = handler.excel_import_serializer_class(
    data=rows,
    many=True,
    context={**context, "request": request, "import_file": file},
)
serializer.is_valid(raise_exception=True)

with transaction.atomic():
    actions = serializer.save()
```

`is_valid()` applique les validations DRF ; `save()` crée les actions et leur associe le fichier importé.
