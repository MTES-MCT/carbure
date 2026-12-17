from rest_framework import serializers

from core.serializers import EntityPreviewSerializer
from traceability.models import Action, Industry
from traceability.models.action_status import ActionStatus
from traceability.serializers.certificate import ActionCertificateSerializer
from traceability.serializers.inherited_fields import ActionInheritedFieldsSerializer
from traceability.serializers.material import MaterialSerializer
from traceability.serializers.site import ActionSiteSerializer
from traceability.serializers.total_emissions import ActionTotalEmissionsSerializer


class ActionParentSerializer(serializers.ModelSerializer):
    """Small representation used for the parent action relation."""

    holder = EntityPreviewSerializer(read_only=True)

    class Meta:
        model = Action
        fields = ["id", "holder", "pos_id", "working_date"]


class ActionSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=ActionStatus.STATUSES, read_only=True, allow_null=True)
    holder = EntityPreviewSerializer(read_only=True)
    parent = ActionParentSerializer(read_only=True, required=False, allow_null=True)
    material = MaterialSerializer(read_only=True, allow_null=True)
    site = ActionSiteSerializer(read_only=True)
    certificate = ActionCertificateSerializer(read_only=True, allow_null=True)

    total_emissions = ActionTotalEmissionsSerializer(read_only=True, allow_null=True)
    inherited_fields = ActionInheritedFieldsSerializer(read_only=True)
    quantity_available = serializers.DecimalField(max_digits=13, decimal_places=3, read_only=True, default=0)
    carbure_id = serializers.CharField(read_only=True, label="Identifiant Carbure")

    class Meta:
        model = Action
        exclude = ["file"]


class ActionQuerySerializer(serializers.Serializer):
    industry = serializers.ChoiceField(choices=Industry.choices)


class ActionExcelUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
