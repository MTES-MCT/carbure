from decimal import Decimal, InvalidOperation

from rest_framework import serializers

from core.models import CarbureLot, Entity
from core.serializer_fields import CachedPrimaryKeyRelatedField
from core.utils import check_file_size_and_extension
from saf.models import SafTicket, SafTicketSource
from saf.models.saf_logistics import SafLogistics
from transactions.models import Airport


class SafTicketExcelImportRequestSerializer(serializers.Serializer):
    file = serializers.FileField()
    mode = serializers.ChoiceField(choices=["validate", "create"])

    def validate_file(self, value):
        return check_file_size_and_extension(value, max_size_mb=10, extensions=[".xlsx"])


class SafExcelBooleanField(serializers.BooleanField):
    def to_internal_value(self, data):
        if data in (False, "NON", ""):
            return False
        if data in (True, "OUI"):
            return True
        self.fail("invalid", input=data)


class SafExcelPosField(serializers.CharField):
    def to_internal_value(self, data):
        if isinstance(data, float) and data.is_integer():
            data = int(data)
        return super().to_internal_value(data)


class SafTicketExcelRowSerializer(serializers.Serializer):
    ticket_source_id = CachedPrimaryKeyRelatedField(
        queryset=SafTicketSource.objects.all(),
        cache_key="ticket_source_cache",
        error_messages={"does_not_exist": "Source indisponible pour cette entité et cette année."},
    )
    pos_number = SafExcelPosField(
        required=False,
        default="",
        allow_blank=True,
        allow_null=True,
        max_length=CarbureLot._meta.get_field("pos_number").max_length,
        error_messages={"max_length": "Numéro POS trop long."},
    )
    volume = serializers.CharField()
    client = CachedPrimaryKeyRelatedField(
        queryset=Entity.objects.all(),
        cache_key="client_cache",
        error_messages={"does_not_exist": "Client non éligible ou inconnu."},
    )
    assignment_period = serializers.IntegerField(error_messages={"invalid": "La période doit être au format AAAAMM."})
    consumption_type = serializers.ChoiceField(
        choices=SafTicket.CONSUMPTION_TYPES,
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        error_messages={"invalid_choice": "Type de consommation inconnu."},
    )
    shipping_method = serializers.ChoiceField(
        choices=SafLogistics.SHIPPING_METHODS,
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        error_messages={"invalid_choice": "Mode d'expédition inconnu."},
    )
    has_intermediary_depot = SafExcelBooleanField(
        required=False, allow_null=True, default=False, error_messages={"invalid": "Saisir OUI ou NON."}
    )
    reception_airport = CachedPrimaryKeyRelatedField(
        queryset=Airport.objects.filter(is_ue_airport=True),
        cache_key="airport_cache",
        required=False,
        allow_null=True,
        default=None,
        error_messages={"does_not_exist": "Aéroport inconnu ou hors Union européenne."},
    )

    def validate_pos_number(self, value):
        return value or ""

    def validate_volume(self, value):
        try:
            volume = Decimal(value)
            if not volume.is_finite() or volume < 1 or volume.as_tuple().exponent < -2:
                raise ValueError
        except (InvalidOperation, ValueError) as exc:
            raise serializers.ValidationError(
                "Le volume doit être fini, supérieur ou égal à 1 et avoir au plus deux décimales."
            ) from exc
        return volume

    def validate_assignment_period(self, value):
        if value < 100001 or value > 999912 or value % 100 not in range(1, 13):
            raise serializers.ValidationError("La période doit être au format AAAAMM.")
        return value

    def validate_has_intermediary_depot(self, value):
        return bool(value)

    def validate(self, attrs):
        errors = {}
        if attrs["client"].entity_type in (Entity.AIRLINE, Entity.SAF_TRADER) and not attrs["reception_airport"]:
            errors.setdefault("reception_airport", ["Un aéroport est requis pour ce client."])
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class SafTicketExcelImportTicketSerializer(serializers.Serializer):
    ticket_source_id = serializers.IntegerField()
    client = serializers.CharField()
    volume = serializers.FloatField()
    assignment_period = serializers.IntegerField()
    reception_airport = serializers.CharField(allow_null=True)


class SafTicketExcelImportResponseSerializer(serializers.Serializer):
    tickets = SafTicketExcelImportTicketSerializer(many=True)
    created_count = serializers.IntegerField(required=False)


class SafTicketExcelImportRowErrorSerializer(serializers.Serializer):
    row = serializers.IntegerField()
    errors = serializers.DictField(child=serializers.ListField(child=serializers.CharField()))


class SafTicketExcelImportErrorSerializer(serializers.Serializer):
    validation_errors = SafTicketExcelImportRowErrorSerializer(many=True)
    total_errors = serializers.IntegerField()
    total_rows_processed = serializers.IntegerField()
