from datetime import datetime

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from biomethane.models import BiomethaneProductionUnit
from core.decorators import throttle_scope
from core.helpers import send_mail
from core.models import (
    Department,
    Entity,
    EntityCertificate,
    ExternalAdminRights,
    GenericCertificate,
    Pays,
    UserRights,
    UserRightsRequests,
)
from core.permissions import IsVerified
from core.serializers import check_fields_required
from entity.views.registration.search_company import get_department_from_postal_code
from transactions.models import Site


class EntityCompanySerializer(serializers.ModelSerializer):
    registered_country = serializers.SlugRelatedField(queryset=Pays.objects.all(), slug_field="code_pays", required=False)
    certificate_type = serializers.ChoiceField(choices=GenericCertificate.CERTIFICATE_TYPES, required=False)
    certificate_id = serializers.CharField(required=False)

    class Meta:
        model = Entity
        fields = [
            "certificate_type",
            "certificate_id",
            "activity_description",
            "entity_type",
            "name",
            "legal_name",
            "registered_address",
            "registered_city",
            "registered_country",
            "registered_zipcode",
            "registration_id",
            "sustainability_officer",
            "sustainability_officer_email",
            "sustainability_officer_phone_number",
            "website",
            "vat_number",
        ]

    def validate(self, attrs):
        entity_type = attrs.get("entity_type")
        if entity_type == Entity.TRADER:
            check_fields_required(attrs, ["certificate_type", "certificate_id"])
        if entity_type == Entity.BIOMETHANE_PRODUCER:
            check_fields_required(attrs, ["registered_zipcode"])
            department_code = get_department_from_postal_code(attrs["registered_zipcode"])
            try:
                attrs["department"] = Department.objects.get(code_dept=department_code)
            except Department.DoesNotExist:
                raise serializers.ValidationError(
                    {"registered_zipcode": "Le code postal ne correspond à aucun département."}
                )

        attrs.pop("certificate_id", None)
        attrs.pop("certificate_type", None)
        return attrs


class ApplyForNewCompanyError:
    COMPANY_NAME_ALREADY_USED = "COMPANY_NAME_ALREADY_USED"


@extend_schema(
    request=EntityCompanySerializer,
    responses={
        200: OpenApiResponse(
            response={"status": "success"},
            description="Request successful.",
        ),
        400: OpenApiResponse(
            response={"message": ""},
            description="Bad request.",
        ),
    },
    examples=[
        OpenApiExample(
            "Success example",
            value={"status": "success"},
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Bad request",
            value={"message": ""},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@throttle_scope("add-company")
@api_view(["POST"])
@permission_classes([IsVerified])
def add_company_view(request):
    serializer = EntityCompanySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    validated_data = serializer.validated_data
    name = validated_data.get("name")
    duplicated_company = Entity.objects.filter(name=name).first()
    if duplicated_company:
        return Response(
            {"message": ApplyForNewCompanyError.COMPANY_NAME_ALREADY_USED},
            status=status.HTTP_400_BAD_REQUEST,
        )

    department = validated_data.pop("department", None)
    with transaction.atomic():
        entity = Entity.objects.create(
            **validated_data,
            is_enabled=False,
        )
        if entity.entity_type == Entity.BIOMETHANE_PRODUCER:
            BiomethaneProductionUnit.objects.create(
                producer=entity,
                name=entity.name,
                site_type=Site.PRODUCTION_BIOGAZ,
                department=department,
            )

    # Gestion des certificats
    certificate_id = request.data.get("certificate_id")
    certificate_type = request.data.get("certificate_type")

    if (
        validated_data["entity_type"] not in [Entity.AIRLINE, Entity.CPO, Entity.SAF_TRADER]
        and certificate_id
        and certificate_type
    ):
        try:
            original_certificate = GenericCertificate.objects.get(
                certificate_type=certificate_type, certificate_id=certificate_id
            )
            entity_certificate = EntityCertificate.objects.create(entity=entity, certificate=original_certificate)
            entity.default_certificate = entity_certificate.certificate.certificate_id
            entity.save()
        except GenericCertificate.DoesNotExist:
            return Response(
                {"error": "CERTIFICATE_NOT_FOUND"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Demande de droits
    UserRightsRequests.objects.create(
        user=request.user,
        entity=entity,
        role=UserRightsRequests.ADMIN,
        status="PENDING",
    )

    # Notifications par email
    send_email_to_user(entity, request)
    send_email_to_admin(entity, request)

    return Response({"status": "success"})


def send_email_to_user(entity, request):
    # send email to user
    today = datetime.now().strftime("%d/%m/%Y")
    subject = "Demande d'inscription de société enregistrée"
    recipient_list = [request.user.email]

    if settings.WITH_EMAIL_DECORATED_AS_TEST:
        subject = f"TEST {subject}"
        recipient_list = ["carbure@beta.gouv.fr"]

    text_message = f"""
    Bonjour,

    Votre demande d'inscription pour la société {entity.name} a bien enregistrée à la date du {today}.
    L'équipe de la DGEC va étudier votre demande et vous serez notifié lorsque celle-ci aura été traitée.

    Bien cordialement,
    L'équipe CarbuRe
    """

    send_mail(
        request=request,
        subject=subject,
        message=text_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipient_list,
    )


def send_email_to_admin(entity, request):
    today = datetime.now().strftime("%d/%m/%Y")
    subject = "Demande d'inscription de la société " + entity.name

    recipient_list = ["carbure@beta.gouv.fr"]
    if entity.entity_type == Entity.AIRLINE:
        recipient_list += list_dgac_emails()

    if settings.WITH_EMAIL_DECORATED_AS_TEST:
        subject = f"TEST {subject}"
        recipient_list = ["carbure@beta.gouv.fr"]

    text_message = f"""
    Bonjour,

    Une demande d'inscription de société {entity.name} ({entity.entity_type}) a été déposée le {today} par l'utilisateur {request.user.email}.
    Veuillez traiter cette demande dans l'interface administrateur de CarbuRe :

    1 - Allez sur la page 'Sociétés'.
    2 - Selectionnez la société {entity.name}.
    3 - Vérifiez que les informations renseignées sont cohérentes.
    4 - Cliquez sur le bouton "Autoriser la société".

    Bonne journée
    """  # noqa: E501

    send_mail(
        request=request,
        subject=subject,
        message=text_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipient_list,
    )


def list_dgac_emails():
    dgac = ExternalAdminRights.objects.filter(right=ExternalAdminRights.AIRLINE).select_related("entity").first()
    if dgac is None:
        return []
    return dgac.entity.get_users_emails(user__is_staff=False, user__is_superuser=False, role=UserRights.ADMIN)
