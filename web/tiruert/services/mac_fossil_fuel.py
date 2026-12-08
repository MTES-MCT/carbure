from django.db.models import QuerySet
from rest_framework.exceptions import ValidationError

from tiruert.models import MacFossilFuel


def validate_liter_macs(macs: QuerySet[MacFossilFuel]) -> None:
    if macs.exclude(unit="L").exists():
        raise ValidationError({"unit": "This operation only supports MACs in liters, not kg."})
