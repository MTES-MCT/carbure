from rest_framework import serializers

from traceability.serializers.action import ActionSerializer


class SolidBiomassActionSerializer(ActionSerializer):
    ghg_reduction_heat = serializers.DecimalField(max_digits=24, decimal_places=2, read_only=True, allow_null=True)
    ghg_reduction_electricity = serializers.DecimalField(max_digits=24, decimal_places=2, read_only=True, allow_null=True)
