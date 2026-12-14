from django.contrib import admin, messages

from core.models import StoredFile
from traceability.exceptions import NoEligibleActionError
from traceability.models import Action, ActionStatus, Material, MaterialGhgDefault, MaterialTag, RedMaterial
from traceability.services.refuse import refuse
from traceability.services.valorize import valorize


class ActionStatusInline(admin.TabularInline):
    model = ActionStatus
    extra = 0
    readonly_fields = ("created_at",)
    ordering = ("created_at", "id")


class StoredFileActionInline(admin.TabularInline):
    model = Action
    fk_name = "file"
    extra = 0
    show_change_link = True
    fields = ("pos_id", "industry", "site", "holder", "quantity", "working_date")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class LatestStatusFilter(admin.SimpleListFilter):
    title = "Statut"
    parameter_name = "status"

    def lookups(self, request, model_admin):
        return ActionStatus.STATUSES

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(status=self.value())
        return queryset


class MaterialTagInline(admin.TabularInline):
    model = MaterialTag
    extra = 0
    fields = ["type", "value"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "classification", "unit", "lhv", "density", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    list_select_related = ("classification",)
    inlines = (MaterialTagInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class MaterialGhgDefaultInline(admin.TabularInline):
    model = MaterialGhgDefault
    fields = ["distance_min", "distance_max", "eec", "ep", "etd", "eu", "total"]
    readonly_fields = fields
    ordering = ["distance_min"]
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RedMaterial)
class RedMaterialAdmin(admin.ModelAdmin):
    list_display = ["code"]
    search_fields = ["code"]
    inlines = [MaterialGhgDefaultInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.action(description="Valider les actions sélectionnées et créer les certificats")
def valorize_actions_into_certificates(modeladmin, request, queryset):
    try:
        created = valorize(queryset)
    except NoEligibleActionError:
        modeladmin.message_user(request, "Aucune action éligible à valoriser", messages.WARNING)
        return
    modeladmin.message_user(request, f"{len(created)} certificat(s) créé(s).")


@admin.action(description="Refuser les actions sélectionnées")
def refuse_selected_actions(modeladmin, request, queryset):
    try:
        refused = refuse(queryset)
    except NoEligibleActionError:
        modeladmin.message_user(request, "Aucune action éligible à refuser", messages.WARNING)
        return
    modeladmin.message_user(request, f"{len(refused)} action(s) refusée(s).")


@admin.register(Action)
class ActionAdmin(admin.ModelAdmin):
    list_display = (
        "carbure_id",
        "pos_id",
        "industry",
        "type",
        "latest_status",
        "holder",
        "material__name",
        "quantity",
        "material__unit",
        "material__lhv",
        "material__density",
        "site",
        "shipping_date",
        "working_date",
    )
    list_filter = (
        "industry",
        "type",
        "material__unit",
        LatestStatusFilter,
        "material__name",
        "shipping_method",
    )
    readonly_fields = ("carbure_id",)

    @admin.display(description="Identifiant Carbure", ordering="id")
    def carbure_id(self, obj):
        return obj.carbure_id

    search_fields = (
        "carbure_id",
        "pos_id",
        "holder__name",
        "material__code",
        "material__name",
        "site__name",
        "certificate__certificate_id",
    )
    raw_id_fields = ("parent", "holder", "material", "site", "certificate", "file")
    list_select_related = ("holder", "material", "site", "certificate")
    date_hierarchy = "working_date"
    inlines = (ActionStatusInline,)
    actions = [valorize_actions_into_certificates, refuse_selected_actions]

    @admin.display(description="Statut", ordering="status")
    def latest_status(self, obj):
        return obj.status


@admin.register(StoredFile)
class StoredFileAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "entity", "user", "created_at")
    list_filter = ("entity",)
    fields = ("entity", "user", "name", "url", "created_at")
    search_fields = ("name", "entity__name", "user__email")
    raw_id_fields = ("user", "entity")
    readonly_fields = ("created_at",)
    list_select_related = ("entity", "user")
    inlines = (StoredFileActionInline,)
