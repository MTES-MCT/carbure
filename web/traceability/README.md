# Traceability

Noyau partagé des **actions** (lots). Une filière ne duplique pas ce module : elle branche un **handler**.

| Doc                                                    | Sujet                                           |
| ------------------------------------------------------ | ----------------------------------------------- |
| [`docs/parent_chain.md`](docs/parent_chain.md)         | Parcours récursif, filtres, ajout d'une colonne |
| [`docs/inherited_fields.md`](docs/inherited_fields.md) | Règles des champs hérités                       |
| [`docs/total_emissions.md`](docs/total_emissions.md)   | Formule du cumul GES                            |
| [`docs/excel.md`](docs/excel.md)                       | Colonnes et import Excel                        |
| [`docs/action_flows.md`](docs/action_flows.md)         | Flows de création et autorisations des statuts  |

## Choix de conception

- **La valorisation recopie la quantité.** `valorize()` crée un enfant `VALORIZE` avec la `quantity` du parent et sans matière. Rien n’est converti ni figé en MJ.
- **Un transfert prend une partie de la quantité du parent.** `TRANSFER` naît en `PENDING` depuis une `VALORIZE` en `CREATED`, ouverte par la station qui détient ce parent, vers un redevable. Un `TRANSFER` en `ACCEPTED` peut aussi ouvrir un `TRANSFER` en `PENDING` : le redevable qui détient ce volume le cède à un autre redevable. Le volume du redevable est cette cession acceptée. Le client envoie la quantité ; `working_date` est le jour de la création et `pos_id` reste vide.
- **`quantity` est strictement positive.** Contrainte SQL `action_quantity_positive` (`quantity > 0`), en plus du contrôle à la création.
- **`quantity` et `quantity_available` sont renvoyés tels quels.** `quantity` est la valeur stockée. `quantity_available` vaut `quantity` moins la somme des `quantity` des enfants directs, hors `DELETED`. Même unité que `quantity`. Pas de conversion en masse, volume ou énergie. `quantity_available` est toujours renvoyée : 0 si elle n'a pas été calculée.
- **La liste filtre la quantité restante en trois états.** `quantity_available=true` ne garde que `> 0`. `quantity_available=false` ne garde que `= 0`. Sans paramètre, toutes les actions sont renvoyées. Le manager ne retire pas ces lignes.
- **L'entité connectée peut ne voir que ce qu'elle détient, ou que ce qu'elle a émis.** `side=recipient` garde les actions dont elle est le détenteur. `side=sender` garde celles dont elle détient le parent, sans celles dont elle est aussi le détenteur. Sans `side`, le périmètre du handler ne change pas. Toute autre valeur répond 400. L'admin n'envoie pas ce paramètre.
- **La liste filtre par le nom du détenteur et par le nom de l'émetteur.** `recipient` garde les actions détenues par ces entités. `sender` garde celles dont le parent est détenu par ces entités, même si elles détiennent aussi la ligne. Les deux acceptent plusieurs noms. Le champ renvoyé sur l'action, et le tri, restent `holder`. Le parent embarque aussi son détenteur, pour afficher l'émetteur.
- **La liste renvoie `total_quantity`.** Somme de `quantity` sur le queryset filtré, avant la page. Les valeurs sont additionnées telles quelles, sans conversion d’unité. Comme `quantity`, ce total est un décimal sérialisé en chaîne.
- **La liste suit la date du dernier statut, décroissante, puis `id`.** Accepter, refuser ou annuler fait remonter la ligne. `working_date` reste la période filtrée. Un `order_by` explicite remplace cet ordre : `-working_date,-latest_status` remet le mois devant, puis le statut le plus récent.

## Modèle

| Concept        | Rôle                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Action`       | `carbure_id` (champ stocké `C{année}-{filière}-{code aléatoire sur 12 caractères alphanumériques}`, généré avec `secrets` à la création ; l’année vient de `created_at`, la filière du champ `industry` ; l’identifiant est ensuite conservé), `created_at` (posé à l’enregistrement), `pos_id` (PoS optionnel, unique s’il est renseigné), détenteur, matière, quantité, site, logistique, GES. Fichier source optionnel (`file` → `core.StoredFile`, renseigné à l’import Excel, non exposé à l’API) |
| `ActionStatus` | Historique de workflow (`CREATED`, `PENDING`, …). Le statut courant est annoté sur le queryset                                                                                                                                                                                                                                                                                                                                                          |
| `Material`     | Catalogue (`code`, `name`, `description`, `classification`, `unit`, `lhv`, `density`). La classification est optionnelle ; l’unité native de `quantity` vit ici. Facteurs optionnels, ou strictement > 0                                                                                                                                                                                                                                                |
| `MaterialTag`  | Étiquette associée à une matière, définie par un type et une valeur. Le triplet matière, type, valeur est unique ; les valeurs autorisées dépendent du type                                                                                                                                                                                                                                                                                             |

Import des matières :

```bash
uv run python web/traceability/fixtures/load_materials.py
```

Fichier : [`fixtures/materials.csv`](fixtures/materials.csv), le catalogue éditable. Chargé automatiquement au deploy (`bin/post_deploy.sh`).

Le `DELETE` supprime l'action de la bdd. Il n'est autorisé que pour une action `CONSUME` dont le statut courant est `PENDING` ou `REJECTED`.

Le graphe commun des changements de statut est défini par `ActionStatus.TRANSITIONS`. Le changement de statut vérifie la transition avec `ActionStatus.can_transition(statut de départ, statut d’arrivée)`, puis l'autorisation d'attribuer le statut d'arrivée.

`inherited_fields` et `total_emissions` sont calculés à la lecture par le même parcours de parents ([`docs/parent_chain.md`](docs/parent_chain.md)).

Le viewset restreint le queryset à la filière du handler et aux actions détenues par l'entité ou dont elle détient le parent. Si l'entité satisfait `handler.admin_permission`, elle voit toutes les actions de cette filière.

Les lectures `GET` et `HEAD` passent ensuite par `handler.enrich_queryset(queryset)`, avant les filtres et la pagination. Le hook est neutre par défaut ; biomasse solide y ajoute ses réductions GES à partir du site de chaque action. Il s'applique aussi aux lectures `/filters/` et `/years/`. Pour la liste, le détail et la réponse de création, `ActionViewset.enrich_actions` recharge les actions sélectionnées avec les annotations communes et rappelle le hook du handler pour les annotations métier.

## Ce que la filière personnalise

Tout passe par `ActionIndustryHandler`, chargé via le query param `industry` (`handlers/registry.py`).

| Surcharge                                                 | Effet                                                                                                                    |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `lookups`                                                 | Listes de choix `material` / `site` / `certificate` (API, Excel, validation)                                             |
| `excel_import_serializer_class`                           | Template, parsing et validation d’import — voir [`docs/excel.md`](docs/excel.md)                                                                                  |
| `action_creation_serializers`                             | Serializers de création associés aux types d'action ; ceux de la filière complètent ou remplacent les valeurs par défaut |
| `action_status_authorizations`                            | Prédicats d'attribution par couple `(type d'action, statut)` ; la filière définit l'ensemble de ses règles               |
| `read_permission`, `write_permission`, `admin_permission` | Droits pour chaque endpoint. H2 surcharge `get_permissions` pour `create` et `status`                                    |
| `enrich_queryset`                                       | Annotations métier de lecture, après le scoping des droits et avant les filtres, le tri et la pagination               |
| `action_creation_flow`                                    | Liens de création déclarés par la filière                                                                                |

Le `POST` de création utilise `action_creation_flow` pour valider le lien de création et le statut initial demandé via `status`, puis vérifie le prédicat correspondant directement dans `action_status_authorizations` du handler ; voir [`docs/action_flows.md`](docs/action_flows.md).

Le registre `ACTION_HANDLERS` associe le code filière (`Industry.choices`) à la classe handler, dans l’app de la filière (`web/<filiere>/handlers/`).

Côté front, les catalogues (`useActionFields`, `useActionColumns`, `useActionFilters`) sont **composés** par la page filière : ordre, libellés, options (types de site, etc.). `AcceptActionButton` et `RejectActionButton` changent le statut. Ils fixent le statut, l'icône et la priorité, et reçoivent leurs phrases en props. Le bouton s'affiche si l'entité peut écrire. `useCertificateStatusButtons` expose ces boutons avec les phrases d'un certificat. Passer `label` ou `successMessage` en remplace une. L’année n’est pas dans l’URL : c’est un filtre de liste, à plusieurs valeurs. Sans valeur, la liste porte sur toutes les années. Une page peut passer `tabs` à `ActionsPage`. La route est alors `:tab?` : `tab` est la clé de l’onglet, et sa `query` s’ajoute à `fixedQuery`. Sans `tab`, ou avec une clé inconnue, la page ouvre le premier onglet. Une page peut passer `emptyState` : il remplace la liste quand elle est chargée, sans filtre, et sans résultat.

`quantity` affiche la quantité **stockée** avec l’unité de la matière stockée, ou celle de `previous_material` quand l’action n’en a pas.

---

## Tests

```bash
make test-backend module=traceability
```
