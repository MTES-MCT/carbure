# Configurer les flows et les autorisations

Chaque filière configure son handler, qui hérite d'`ActionIndustryHandler`. L'exemple ci-dessous reprend la configuration de [`H2ActionHandler`](../../h2/handlers/action.py).

## Déclarer les créations possibles

`action_creation_flow` contient des liens de la forme `(état du parent, état initial de la nouvelle action)`. Un état est un couple `(type, statut)`.

```python
action_creation_flow = [
    (None, (Action.CONSUME, ActionStatus.PENDING)),
    ((Action.CONSUME, ActionStatus.PENDING), (Action.VALORIZE, ActionStatus.CREATED)),
    ((Action.VALORIZE, ActionStatus.CREATED), (Action.TRANSFER, ActionStatus.PENDING)),
    ((Action.TRANSFER, ActionStatus.ACCEPTED), (Action.TRANSFER, ActionStatus.PENDING)),
    ((Action.TRANSFER, ActionStatus.ACCEPTED), (Action.RETIRE, ActionStatus.ACCEPTED)),
]
```

Le premier lien permet de créer une action `CONSUME` en `PENDING`, sans parent (`None`). Le second permet de créer une action `VALORIZE` en `CREATED`, avec une action `CONSUME` actuellement en `PENDING` comme parent. Le troisième permet de créer une action `TRANSFER` en `PENDING`, avec une action `VALORIZE` actuellement en `CREATED` comme parent. Le suivant part d'un `TRANSFER` en `ACCEPTED` et crée une nouvelle cession en `PENDING`. Le dernier part du même parent et crée un `RETIRE` en `ACCEPTED` : le redevable retire une partie du volume qu'il détient. Aucun lien ne part d'un `RETIRE`.

La création est refusée si aucun lien ne correspond exactement au parent, au type et au statut demandés. Le parent doit aussi appartenir à la même filière.

## Définir qui peut attribuer un statut

`action_status_authorizations` associe chaque couple `(type d'action, statut)` à une fonction d'autorisation.

```python
action_status_authorizations = {
    (Action.CONSUME, ActionStatus.PENDING): is_hrs_holder,
    (Action.CONSUME, ActionStatus.ACCEPTED): is_h2_admin,
}
```

Chaque clé est un couple `(type, statut)`. La fonction dit qui peut l'attribuer. La liste complète est celle du handler de la filière.

La fonction reçoit trois entités : l'entité qui agit, le détenteur de l'action et le détenteur du parent (`None` sans parent). Par exemple, [`is_hrs_holder`](../../h2/handlers/authorization.py) vérifie que l'entité est une station HRS et agit pour elle-même :

```python
def is_hrs_holder(actor, holder, parent_holder):
    return actor.entity_type == Entity.HRS and holder == actor
```

Sans règle pour le couple `(type, statut)`, ou si la fonction renvoie `False`, l'opération est refusée.

## Changer le statut d'une action existante

Une transition est le passage d'un statut à un autre pour une même action. `ActionStatus.TRANSITIONS`, défini dans [`models/action_status.py`](../models/action_status.py), liste les couples `(statut de départ, statut d'arrivée)` possibles, communs à toutes les filières. Par exemple :

```python
# Extrait de ActionStatus.TRANSITIONS :
(PENDING, ACCEPTED),  # Une action en attente peut être acceptée.
(PENDING, REJECTED),  # Une action en attente peut être rejetée.
```

Le changement de statut vérifie deux conditions : le couple demandé figure dans cette liste et la fonction d'autorisation permet d'attribuer le statut d'arrivée.

```python
# Transition existante pour une action CONSUME en attente :
ActionStatus.can_transition(ActionStatus.PENDING, ActionStatus.ACCEPTED)  # True
# L'autorisation is_h2_admin est ensuite vérifiée pour CONSUME / ACCEPTED.
```

`action_creation_flow` sert à créer une nouvelle action. Passer une action existante de `PENDING` à `ACCEPTED` conserve la même action et ajoute une entrée à son historique de statuts.

Plusieurs actions de la page changent de statut ensemble via `POST /traceability/actions/status/`. Le corps envoie `ids` et `status`. Chaque action reçoit les deux contrôles ci-dessus. Si l'une est refusée, aucune n'est modifiée.

## Permettre la création par l'API

Le flow et l'autorisation ne suffisent pas : le type doit aussi avoir un serializer de création, qui hérite d'[`ActionCreationSerializer`](../serializers/creation/serializer.py). La base fournit ceux de `CONSUME`, de `TRANSFER` et de `RETIRE` :

```python
action_creation_serializers = {
    Action.CONSUME: ConsumptionSerializer,
    Action.TRANSFER: TransferSerializer,
    Action.RETIRE: RetireSerializer,
}
```

La filière peut ajouter ou remplacer des serializers ; les autres entrées de base restent disponibles. Actuellement, `VALORIZE` n'a pas de serializer de création, même si son lien figure dans le flow H2. [`TransferSerializer`](../serializers/transfer.py) n'accepte que `quantity` : il date le transfert au jour de la création et laisse `pos_id` vide. [`RetireSerializer`](../serializers/retire.py) est indépendant : il n'accepte que `quantity`, et `working_date` est le jour du retrait.

Les endpoints d'écriture utilisent `write_permission`. H2 surcharge `get_permissions` pour `create`, `status` et `bulk_status` : `HasHRSWriteRights | HasTiruertLiableWriteRights`. L'import et la suppression restent `HasHRSWriteRights`. Autoriser `is_h2_admin` dans les règles ne donne donc pas, à lui seul, accès à la création aux administrateurs. Une cession `TRANSFER` en `PENDING` est ouverte par la station qui détient le parent, ou par le redevable qui détient ce parent, vers un autre redevable (`can_transfer`). Elle passe à `ACCEPTED` ou `REJECTED` seulement si l'acteur est le détenteur et qu'il est redevable (`is_liable_holder`). Un `RETIRE` en `ACCEPTED` est ouvert par ce même redevable, pour lui-même (`can_liable_retire`). `ACCEPTED` n'a pas de transition sortante : le certificat retiré ne change plus de statut. L'émetteur, station ou redevable, peut passer une cession en `DELETED` (`is_transfer_emitter`) : la quantité du parent redevient disponible. La règle ne voit pas le statut de départ, donc cela couvre une cession `REJECTED` et une cession encore `PENDING`. L'écran propose la confirmation d'un refus, et l'annulation d'un envoi encore en attente. La lecture H2 inclut les stations et ces redevables : sans ce droit, le queryset scopé répond 404 avant l'autorisation.

### La matrice est toujours validée

[`create`](../views/action.py) appelle [`ActionAuthorizationSerializer`](../serializers/creation/authorization.py) sur le corps avant le serializer du type. `validate` ne voit que des valeurs déjà lues : un parent introuvable reste l'erreur du champ. Une fois le parent chargé, un flow refusé ou un `can_assign_status` refusé répondent `Opération non autorisée.`

L'enfant ne liste que les champs métier. `type`, `status`, `holder` et `parent` sont quand même relus ensuite, pour les écrire dans `validated_data`.

```python
class ConsumptionSerializer(ActionCreationSerializer):
    class Meta(ActionCreationSerializer.Meta):
        fields = ["pos_id", "quantity", "working_date", ...]
```

Un `POST` d'`CONSUME` doit donc quand même envoyer `type`, `status` et `holder`. Ces trois valeurs, plus `parent` s'il est présent, se retrouvent dans `validated_data` sans être déclarées par l'enfant.

### Seuls les champs listés sont contrôlés

[`field_checks`](../serializers/creation/serializer.py) associe un champ à une méthode. La méthode ne tourne que si l'enfant a mis le champ dans `Meta.fields`. Aujourd'hui, la règle commune est la quantité : strictement positive, et au plus égale à la quantité restante du parent.

Quand le corps contient un `parent`, [`create`](../views/action.py) verrouille cette ligne avant de contrôler la quantité. La création suivante attend la fin de la première, puis relit `quantity_available`. Deux créations simultanées du même parent ne peuvent plus dépasser le reste.

Remplacer la règle pour un type :

```python
class ChildSerializer(ActionCreationSerializer):
    class Meta(ActionCreationSerializer.Meta):
        fields = ["quantity"]

    def check_quantity(self, quantity, attrs):
        quantity = super().check_quantity(quantity, attrs)
        ...
        return quantity
```

Ajouter une règle pour un autre champ :

```python
def field_checks(self):
    return {**super().field_checks(), "shipping_distance": self.check_shipping_distance}

def check_shipping_distance(self, distance, attrs):
    ...
    return distance
```

La méthode lève un message, pas un dictionnaire de champs. `validate` range l'erreur sous le nom du champ. Plusieurs champs en erreur reviennent ensemble.

### Ce que le serializer écrit

`type`, `holder` et `parent` sont des colonnes : ils sont enregistrés tels que le client les a envoyés. `status` n'est pas une colonne. `create` le retire du modèle, et la vue crée l'`ActionStatus` avec `serializer.validated_data["status"]`. `industry` vient du handler, pas du corps.

### Ce que le front voit

Le schéma du `POST` est [`ActionCreateRequestSerializer`](../serializers/creation/serializer.py). Il ne valide pas. Il décrit les champs envoyables : les quatre champs de la matrice, plus les champs d'action, sans `industry`. `working_date` est optionnel : le front l'envoie quand il connaît la date, sinon le serveur la remplit. `industry` est le query param. `status` y est obligatoire et envoyable.
