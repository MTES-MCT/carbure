# Import Excel des actions

Le serializer est la définition unique du template, du parsing, de la validation et de la création.
Les fonctions de `services/excel_parser.py` prennent en charge la lecture et le contrôle de structure ;
`services/excel_template.py` génère le classeur. Le mixin de template appelle directement ce service.
Le handler choisit `excel_import_serializer_class` et fournit les lookups de sa filière.
Pour l'import, le mixin valide le fichier avec `ActionExcelUploadSerializer`, appelle le parser puis valide
les lignes avec le serializer de filière via `is_valid(raise_exception=True)`.
Il formate les erreurs avec les numéros de ligne Excel, puis appelle `save()` dans une transaction atomique.

```python
from datetime import date

from core.excel import ExcelColor
from traceability.handlers.action import ActionIndustryHandler
from traceability.serializers.excel import (
    ActionExcelImportSerializer,
    DeliveryYearField,
    EmissionField,
    MaterialField,
    QuantityField,
)


class SolidBiomassImportSerializer(ActionExcelImportSerializer):
    material = MaterialField(label="Combustible")
    quantity = QuantityField(label="Quantité livrée (kg)")
    delivery_year = DeliveryYearField()
    eec = EmissionField(label="EEC")
    etd = EmissionField(label="ETD", style={"background": ExcelColor.ORANGE})

    class Meta(ActionExcelImportSerializer.Meta):
        fields = ["material", "quantity", "delivery_year", "eec", "etd"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs["working_date"] = date(attrs.pop("delivery_year"), 12, 31)
        return attrs


class SolidBiomassHandler(ActionIndustryHandler):
    excel_import_serializer_class = SolidBiomassImportSerializer
```

```python
from traceability.services.excel_parser import parse_file
from traceability.services.excel_template import generate_template

handler = SolidBiomassHandler()
context = {**context, "handler": handler}
serializer = handler.excel_import_serializer_class(context=context)
title = serializer.template_title
template = generate_template(serializer.excel_fields, title)
rows = parse_file(file, serializer.excel_fields, title)
serializer = SolidBiomassImportSerializer(data=rows, many=True, context=context)
serializer.is_valid(raise_exception=True)
serializer.save()  # Fournir les autres attributs requis par le modèle pour créer les objets.
```

`generate_template(fields, title)` renvoie un fichier binaire temporaire sur disque, positionné au début.
Le nom du fichier reprend le titre en snake case et un UUID pour isoler chaque génération.
La vue utilise `core.excel.ExcelResponse`, qui reprend ce nom pour le téléchargement, puis ferme et supprime le fichier
après avoir lu son contenu.
Le serializer d'actions définit le titre `Actions` par défaut ; H2 utilise `Lots H2`.
Le titre se configure dans `Meta.template_title` (par exemple `"Lots H2"`).
La propriété `serializer.template_title` renvoie ce titre, ou `"Import"` s'il n'est pas défini dans `Meta`.

Les champs viennent de `self.fields` : héritage DRF, ordre de `Meta.fields`, champs déduits du modèle,
`Meta.extra_kwargs` et surcharges de `get_fields()` sont respectés. Les champs `read_only` sont exclus ;
les champs `write_only` sont inclus. Un champ calculé comme `delivery_year` peut être déclaré sans exister sur le modèle.

Métadonnées utilisées :

- `label` : en-tête unique de la colonne ; le nom du champ sert de repli.
- `help_text` : ligne d'aide, présente si au moins un champ en définit une.
- `style["background"]` : couleur de fond des en-têtes, aides et cellules, à choisir dans `core.excel.ExcelColor`
  (`BLUE`, `ORANGE`, `GREEN`).
- `choices` : valeurs des listes déroulantes ; `LabelChoiceField` affiche et accepte les libellés.
- `SlugRelatedField` : options obtenues par `get_queryset()` et `slug_field`.

Les constructeurs préconfigurés dans `serializers/excel.py` sont des `functools.partial`.
Un appel peut remplacer `label`, `help_text`, `style`, `required`, etc. Les dictionnaires passés en surcharge remplacent
le dictionnaire par défaut. `LookupSlugRelatedField(lookup="material", slug_field="name")` appelle
`context["handler"].lookups.material(context.get("entity"))`. La résolution des relations est mise en cache dans
le contexte de validation pour les imports de plusieurs lignes.

`parse_file(file, fields, title)` renvoie une liste de dictionnaires utilisant les noms des champs, sans convertir les cellules ni
résoudre les relations. Les dates Excel restent utilisables par `ExcelDateField` et `ExcelMonthYearField`.
Les colonnes peuvent être réordonnées. Les feuilles absentes, en-têtes manquants, inconnus ou dupliqués et lignes
d'aide modifiées déclenchent `ExcelParseError`. Les lignes vides finales du template sont retirées ; si aucune ligne
de données ne reste, le parser lève `ExcelEmptyFileError`, qui hérite de `ExcelParseError`. Les lignes vides
intermédiaires restent présentes pour conserver les numéros de ligne des erreurs.

Les erreurs de structure sont renvoyées par la vue sous `{"error": "INVALID_FILE"}` ; un fichier sans données sous
`{"error": "EMPTY_FILE"}`. Les erreurs DRF restent dans `validation_errors`, avec le numéro de ligne Excel.

Pour définir un import de filière, hériter directement de `ActionExcelImportSerializer`, qui déclare les champs
partagés par défaut. Les champs inclus et leur ordre sont définis dans `Meta.fields`.
Seuls les champs supplémentaires et les surcharges sont déclarés dans le serializer de filière,
à partir des constructeurs partagés de `serializers/excel.py` (`EiField()`, `ShippingDateField()`, etc.).
Les libellés, aides, couleurs et règles par défaut vivent sur ces constructeurs ; seules les différences de la filière
sont surchargées. Étendre `ActionExcelImportSerializer.Meta`, qui fournit `model = Action`,
`list_serializer_class = ActionExcelImportListSerializer` et `template_title = "Actions"`.
Définir l'ordre des colonnes dans `Meta.fields`, puis référencer la classe dans le handler.
Chaque serializer d'import de filière possède un module dédié, par exemple
`h2/serializers/action_excel_import.py` pour les actions H2. Les nouveaux fields et les extensions des fields
partagés sont définis à l'extérieur du serializer, dans `h2/serializers/action_excel_import.py`, sous forme de constructeurs
`partial` importables. Le serializer les instancie sans redéfinir leurs métadonnées.
Sans serializer d'import configuré, les endpoints d'import et de template répondent 405. H2 suit ce schéma : les champs de transport peuvent
être obligatoires selon les autres cellules, et `validate()` additionne `etd1` et `etd2` dans `etd`.
Les champs hors modèle, dont la masse transportée, sont validés puis écartés à la création des actions.

Le serializer de filière ajoute le `type` aux données validées dans `validate()` : H2 fournit `Action.CONSUME`, une autre filière peut le déduire de chaque ligne. Il définit également `Meta.initial_status` (H2 : `ActionStatus.PENDING`). `ActionExcelImportListSerializer.create()` délègue au service `create_actions_from_excel()` dans `services/action_excel_import.py`, qui enregistre le fichier, crée les actions en conservant le type des lignes et passe explicitement ce statut à `Action.bulk_create()` ; le statut fourni s'applique à toutes les actions du fichier. Le service retire le fichier du stockage si la création échoue. Ces valeurs ne créent pas de colonnes dans le template.

Les émissions sont positives ou nulles et tronquées à 10 décimales (`Decimal(13, 10)`). La quantité est tronquée
à 3 décimales et doit rester strictement positive après troncature. `pos_id` reste obligatoire et unique dans le fichier.
`carbure_id` est généré à la création et n'est pas une colonne d'import.

Un import réussi enregistre le fichier dans `core.StoredFile` et le lie aux actions. Un import invalide ne persiste
rien. La création reste atomique ; si elle échoue après l'upload, le fichier est retiré du stockage.
Côté front, `excelImport.fieldLabels` permet d'associer les noms de champs aux libellés des erreurs.
