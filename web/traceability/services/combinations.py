import json

from django.http import QueryDict
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError

from traceability.filters import ActionFilter

# order_by sorts the list. It is not part of a combination.
COMBINATION_FIELDS = set(ActionFilter.base_filters) - {"order_by"}


def parse_combinations(raw):
    """JSON list of filter objects. Each object uses the list filters."""
    try:
        parsed = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        raise ValidationError({"combinations": _("La liste de combinaisons doit être du JSON.")})

    if not isinstance(parsed, list) or len(parsed) == 0:
        raise ValidationError({"combinations": _("Au moins une combinaison est requise.")})

    for combination in parsed:
        if not isinstance(combination, dict):
            raise ValidationError({"combinations": _("Chaque combinaison est un objet de filtres.")})
        unknown = set(combination) - COMBINATION_FIELDS
        if unknown:
            names = ", ".join(sorted(unknown))
            raise ValidationError({"combinations": _("Filtre inconnu : %s.") % names})

    return parsed


def match_any_combination(queryset, combinations, request):
    """Rows that match at least one combination, each row once.

    Ids are collected in Python. A combination can walk the parent chain, and
    MySQL rejects that walk nested inside another query.
    """
    ids = []
    for combination in combinations:
        ids.extend(_filter_combination(queryset, combination, request).values_list("pk", flat=True))
    return queryset.filter(pk__in=ids)


def count_combinations(queryset, combinations, request):
    """One count per combination, in the same order. A row can be counted twice."""
    return [_filter_combination(queryset, combination, request).count() for combination in combinations]


def _filter_combination(queryset, combination, request):
    data = QueryDict(mutable=True)
    for key, value in combination.items():
        if value is None:
            continue
        if isinstance(value, bool):
            data[key] = "true" if value else "false"
        elif isinstance(value, list):
            data.setlist(key, ["" if item is None else str(item) for item in value])
        else:
            data[key] = str(value)

    return _run_filter(data, queryset, request)


def _run_filter(data, queryset, request):
    filterset = ActionFilter(data, queryset=queryset, request=request)
    if not filterset.is_valid():
        raise ValidationError(filterset.errors)
    return filterset.qs
