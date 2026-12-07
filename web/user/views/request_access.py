from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from core.helpers import send_mail
from core.models import Entity, UserRights, UserRightsRequests
from core.permissions import IsVerified
from user.serializers import RequestAccessSerializer, ResponseSuccessSerializer
from user.services.emails import (
    get_request_access_email_biomethane_producer,
    get_request_access_email_default,
)
from user.services.request_access import lock_auto_join_permission


@extend_schema(
    examples=[
        OpenApiExample(
            "Example of response.",
            value={"status": "success"},
            request_only=False,
            response_only=True,
        ),
    ],
    request=RequestAccessSerializer,
    responses={200: ResponseSuccessSerializer},
)
@api_view(["POST"])
@permission_classes([IsVerified])
def request_entity_access(request, *args, **kwargs):
    serializer = RequestAccessSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    entity = serializer.validated_data.get("entity_id")
    comment = serializer.validated_data.get("comment")
    role = serializer.validated_data.get("role")

    auto_accepted = False
    with transaction.atomic():
        if not request.user.is_staff:
            entity = get_object_or_404(Entity.objects.select_for_update(), pk=entity.pk)
        if request.user.is_staff or lock_auto_join_permission(request.user, entity):
            rr, _ = UserRightsRequests.objects.update_or_create(
                user=request.user,
                entity=entity,
                defaults={"comment": comment, "role": role, "status": "ACCEPTED"},
            )
            UserRights.objects.update_or_create(
                user=rr.user,
                entity=entity,
                defaults={"role": rr.role, "expiration_date": rr.expiration_date},
            )
            auto_accepted = True
        else:
            UserRightsRequests.objects.update_or_create(
                user=request.user,
                entity=entity,
                defaults={"comment": comment, "role": role, "status": "PENDING"},
            )

    if auto_accepted:
        return Response({"status": "success"})

    if entity.entity_type == Entity.BIOMETHANE_PRODUCER:
        recipient_list, email_subject, message = get_request_access_email_biomethane_producer(entity, request.user, comment)
    else:
        recipient_list, email_subject, message = get_request_access_email_default(entity, request.user, comment)

    send_mail(
        request=request,
        subject=email_subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipient_list,
    )

    return Response({"status": "success"})
