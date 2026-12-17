# Import Excel des actions

Comment une filière **étend** le template et l’import, sans recopier le noyau.

Flux : `excel_columns` (template) → parse (`header` → `key`) → serializer du handler → `create`.

Les postes GES (`eec`, `el`, `ei`, `ep`, `etd`, `eu`, `eccs`, `esca`, `eccr`, et pour H2 `etd1` / `etd2`) passent par `TruncatingDecimalField` en `Decimal(13, 10)` : 3 chiffres avant la virgule, et les chiffres au-delà de 10 décimales sont coupés. Un flottant Excel affiché `15,339` peut être stocké `15.339000000000002` ; sans cette coupe, la cellule est refusée pour dépassement des 13 chiffres. H2 additionne `etd1` et `etd2` après troncature. `quantity` est aussi un `TruncatingDecimalField`, coupé à 3 décimales : une valeur qui tombe à `0` est une erreur de cellule.
Les clés qui ne sont pas des champs du modèle `Action` sont **écartées** au `create` générique.

`pos_id` est obligatoire dans le fichier : une cellule vide est une erreur de ligne. Le champ reste optionnel sur le modèle. `carbure_id` n’est pas une colonne du fichier Excel : il est généré à la création et stocké sur l’action. Son format est `C{année}-{filière}-{code aléatoire sur 12 caractères alphanumériques}` ; le code est généré avec `secrets`.

Un import **réussi** enregistre le fichier Excel en `core.StoredFile` (S3 privé, `traceability/actions/{entity_id}/{YYYYMMDD_HHMMSS}_…`) et le lie à toutes les actions créées (`Action.file`). Un import en erreur (fichier vide, invalide, ou `validation_errors`) ne persiste rien. Si la création des actions échoue après l’upload, la transaction SQL est annulée et le fichier est retiré du storage.

---

## Registre et helper

Les colonnes du noyau vivent dans `ACTION_EXCEL_COLUMNS` (`handlers/excel.py`) : header, commentaire, options (listes déroulantes), couleur.

```python
from traceability.handlers.excel import excel_column, EXCEL_PRODUCTION_COLOR

excel_column("pos_id")
excel_column("material", header="Nature de la matière")  # override
```

Couleurs de section, à réutiliser plutôt que de les redéfinir :

- `EXCEL_PRODUCTION_COLOR`
- `EXCEL_TRANSPORT_COLOR`
- `EXCEL_CONSUMPTION_COLOR`

Le mixin d’import instancie `request.handler.excel_import_serializer_class`.

Erreurs **fichier** (pas une ligne) : `{ "error": "<CODE>" }` — `EMPTY_FILE`, `INVALID_FILE`. Le front traduit le code. Les erreurs de cellules restent dans `validation_errors`. Une colonne peut être déclarée unique dans le fichier : chaque doublon est une erreur de cellule.

**Sans `key`**, la colonne apparaît dans le fichier et **disparaît au parse** : aucune validation, aucune persistence. Toujours poser un `key` dès que la colonne doit être lue.

---

## 1. Champ du noyau (`Action`)

La colonne existe déjà dans le registre. La filière l’inclut (éventuellement en changeant le libellé) ; le serializer générique s’en charge.

```python
class ExampleIndustryHandler(ActionIndustryHandler):
    excel_columns = [
        excel_column("pos_id"),
        excel_column("material", header="Nature de la matière"),
        excel_column("quantity", header="Quantité consommée (kg)"),
        excel_column("site", comment="Liste de choix — nom du site dans Carbure"),
    ]
```

Pour **ajouter** un champ au noyau (toutes filières) : colonne sur `Action` + entrée dans `ACTION_EXCEL_COLUMNS` + champ sur `ActionExcelImportSerializer` + hook front.

---

## 2. Cas temporaire : valider sans stocker

> **Temporaire.** Une colonne Excel à contrôler à l’import sans la persister. Ce n’est pas un pattern à généraliser : dès que la donnée a une vie après l’import, elle va sur `Action` (cas 1) ou une table d’extension filière.  
> Aujourd’hui : `write_only` sur le serializer filière + `excelImport.fieldLabels` au front.

Même `key` + champ serializer ; le `create` générique ignore les clés hors modèle `Action`.

```python
class ExampleIndustryHandler(ActionIndustryHandler):
    excel_import_serializer_class = ExampleIndustryExcelImportSerializer
    excel_columns = [
        {
            "key": "external_ref",
            "header": "Référence interne",
            "comment": "Identifiant dans votre système",
            "color": EXCEL_PRODUCTION_COLOR,
        },
        excel_column("pos_id"),
    ]
```

```python
class ExampleIndustryExcelImportSerializer(ActionExcelImportSerializer):
    external_ref = serializers.CharField(write_only=True)

    class Meta(ActionExcelImportSerializer.Meta):
        fields = [*ActionExcelImportSerializer.Meta.fields, "external_ref"]
```

`required=True` par défaut sur `CharField` : cellule vide → erreur de ligne, même pipeline que le noyau.

Champs optionnels devenus obligatoires selon d'autres cellules : `check_fields_required_when` (`core/serializers.py`) dans le serializer filière. Chaque règle est un `(predicate, fields)` ; toutes les règles qui matchent sont évaluées ensemble, y compris quand d'autres cellules de la ligne sont invalides (`run_validation` rassemble les deux). H2 : `consumed_on_production_site == "Non"` → `shipping_method` / `shipping_distance` / `shipping_date` / `etd1` ; et, dans ce cas, `shipping_method == ROAD` → `shipping_fuel_type`.

Côté front, les erreurs utilisent le `key` (`external_ref`). Pour afficher le libellé Excel :

```ts
excelImport={{
  fieldLabels: { external_ref: t("Référence interne") },
}}
```

