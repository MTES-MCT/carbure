from django.http import HttpResponseForbidden

from core.models import Entity


class EntityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        entity_ids = set(request.GET.getlist("entity_id")) | set(request.POST.getlist("entity_id"))

        if len(entity_ids) > 1:
            return HttpResponseForbidden("Conflicting entity_id")

        entity_id = next(iter(entity_ids), None)
        request.entity = None

        if entity_id and entity_id.isdigit():
            try:
                request.entity = Entity.objects.get(id=entity_id)
            except Entity.DoesNotExist:
                pass

        return self.get_response(request)
