from django.http import HttpResponseForbidden

from core.models import Entity


class EntityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        query_ids = request.GET.getlist("entity_id")
        if query_ids:
            query_id = query_ids[-1]
            if any(value != query_id for value in query_ids):
                return HttpResponseForbidden("Conflicting entity_id")

            if any(value != query_id for value in request.POST.getlist("entity_id")):
                return HttpResponseForbidden("Conflicting entity_id")

        entity_id = request.POST.get("entity_id", request.GET.get("entity_id")) or None
        request.entity = None

        if entity_id and entity_id.isdigit():
            try:
                request.entity = Entity.objects.get(id=entity_id)
            except Entity.DoesNotExist:
                pass

        return self.get_response(request)
