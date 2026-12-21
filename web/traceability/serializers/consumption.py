from traceability.serializers.creation import ActionCreationSerializer


class ConsumptionSerializer(ActionCreationSerializer):
    class Meta(ActionCreationSerializer.Meta):
        fields = [
            "pos_id",
            "material",
            "certificate",
            "quantity",
            "site",
            "shipping_date",
            "supply_country",
            "shipping_distance_min",
            "shipping_distance_max",
            "shipping_method",
            "working_date",
            "eec",
            "el",
            "ei",
            "ep",
            "etd",
            "eu",
            "eccs",
            "esca",
            "eccr",
        ]
