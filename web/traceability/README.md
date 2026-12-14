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
- **Un retrait solde une partie du volume.** `RETIRE` naît en `ACCEPTED` depuis un `TRANSFER` en `ACCEPTED`, ouvert par le redevable qui détient ce volume, pour lui-même. Aucune action ne part d'un `RETIRE`, et son statut ne change plus. Le client envoie la quantité ; `working_date` est le jour du retrait. Les MJ ne sont pas stockés : ils se calculent à l'affichage avec le PCI de la matière héritée.
- **`quantity` est strictement positive.** Contrainte SQL `action_quantity_positive` (`quantity > 0`), en plus du contrôle à la création.
- **`quantity` et `quantity_available` sont renvoyés tels quels.** `quantity` est la valeur stockée. `quantity_available` vaut `quantity` moins la somme des `quantity` des enfants directs, hors `DELETED`. Même unité que `quantity`. Pas de conversion en masse, volume ou énergie. `quantity_available` est toujours renvoyée : 0 si elle n'a pas été calculée.
- **La liste filtre la quantité restante en trois états.** `quantity_available=true` ne garde que `> 0`. `quantity_available=false` ne garde que `= 0`. Sans paramètre, toutes les actions sont renvoyées. Le manager ne retire pas ces lignes.
- **L'entité connectée peut ne voir que ce qu'elle détient, ou que ce qu'elle a émis.** `side=recipient` garde les actions dont elle est le détenteur. `side=sender` garde celles dont elle détient le parent, sans celles dont elle est aussi le détenteur. Sans `side`, le périmètre du handler ne change pas. Toute autre valeur répond 400. L'admin n'envoie pas ce paramètre.
- **La liste filtre par le nom du détenteur et par le nom de l'émetteur.** `recipient` garde les actions détenues par ces entités. `sender` garde celles dont le parent est détenu par ces entités, même si elles détiennent aussi la ligne. Les deux acceptent plusieurs noms. Le champ renvoyé sur l'action, et le tri, restent `holder`. Le parent embarque aussi son détenteur, pour afficher l'émetteur.
- **La liste renvoie `total_quantity`.** Somme de `quantity` sur le queryset filtré, avant la page. Les valeurs sont additionnées telles quelles, sans conversion d’unité. Comme `quantity`, ce total est un décimal sérialisé en chaîne.
- **La liste suit l'ordre du modèle : `working_date` décroissante, puis `id`.** Les dates les plus récentes arrivent en premier. `id` départage deux actions du même jour, dans l'ordre de création. Un `order_by` explicite remplace cet ordre.

## Modèle

| Concept        | Rôle                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Action`       | `carbure_id` (annotation `C{année}-{filière}-{base36 sur 8}`, non stockée ; l’année vient de `created_at`, la filière du champ `industry` ; `10` créé en 2026 en H2 donne `C2026-H2-0000000A`), `created_at` (posé à l’enregistrement), `pos_id` (PoS optionnel, unique s’il est renseigné), détenteur, matière, quantité, site, logistique, GES. Fichier source optionnel (`file` → `core.StoredFile`, renseigné à l’import Excel, non exposé à l’API) |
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

## Ce que la filière personnalise

Tout passe par `ActionIndustryHandler`, chargé via le query param `industry` (`handlers/registry.py`).

| Surcharge                                                 | Effet                                                                                                                    |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `lookups`                                                 | Listes de choix `material` / `site` / `certificate` (API, Excel, validation)                                             |
| `excel_columns`                                           | Colonnes du template et mapping à l’import — voir [`docs/excel.md`](docs/excel.md)                                       |
| `excel_import_serializer_class`                           | Validation d’import (surcharge filière)                                                                                  |
| `action_creation_serializers`                             | Serializers de création associés aux types d'action ; ceux de la filière complètent ou remplacent les valeurs par défaut |
| `action_status_authorizations`                            | Prédicats d'attribution par couple `(type d'action, statut)` ; la filière définit l'ensemble de ses règles               |
| `read_permission`, `write_permission`, `admin_permission` | Droits pour chaque endpoint. H2 surcharge `get_permissions` pour `create` et `status`                                    |
| `scope_queryset`                                          | Filtre sur `industry`, puis détenteur ou parent. Si on est admin, on affiche toutes les données de la filière            |
| `action_creation_flow`                                    | Liens de création déclarés par la filière                                                                                |

Le `POST` de création utilise `action_creation_flow` pour valider le lien de création et le statut initial demandé via `status`, puis vérifie le prédicat correspondant directement dans `action_status_authorizations` du handler ; voir [`docs/action_flows.md`](docs/action_flows.md).

Le registre `ACTION_HANDLERS` associe le code filière (`Industry.choices`) à la classe handler, dans l’app de la filière (`web/<filiere>/handlers/`).

Côté front, les catalogues (`useActionFields`, `useActionColumns`, `useActionFilters`, `useActionStatusActions`) sont **composés** par la page filière : ordre, libellés, options (types de site, etc.). Accepter ou refuser une action en attente se fait avec `AcceptActionButton` et `RejectActionButton`. Les textes par défaut viennent du catalogue et se surchargent comme une colonne. Le bouton s'affiche si l'entité peut écrire. La filière ajoute sa règle avec `canAssign`. L’année n’est pas dans l’URL : c’est un filtre de liste, à plusieurs valeurs. Sans valeur, la liste porte sur toutes les années. Une page peut passer `tabs` à `ActionsPage`. La route est alors `:tab?` : `tab` est la clé de l’onglet, et sa `query` s’ajoute à `fixedQuery`. Sans `tab`, ou avec une clé inconnue, la page ouvre le premier onglet. Une page peut passer `emptyState` : il remplace la liste quand elle est chargée, sans filtre, et sans résultat.

`quantity` affiche la quantité **stockée** avec l’unité de la matière stockée, ou celle de `previous_material` quand l’action n’en a pas.

---

## Tests

```bash
make test-backend module=traceability
```
