from datetime import date

from traceability.serializers.creation import ActionCreationSerializer


class RetireSerializer(ActionCreationSerializer):
    """A quantity retired from a parent action.

    The holder stays on the authorization fields. ``working_date`` is the day of
    the retirement. ``pos_id`` stays empty. Energy in MJ is not stored.
    """

    class Meta(ActionCreationSerializer.Meta):
        fields = ["quantity"]

    def create(self, validated_data):
        validated_data["working_date"] = date.today()
        return super().create(validated_data)
