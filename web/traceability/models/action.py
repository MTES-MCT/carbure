import secrets
import string
from datetime import timezone
from decimal import Decimal

from django.db import models, transaction
from django.db.models import CharField, Q, QuerySet, Value
from django.db.models.functions import Concat, ExtractMonth, ExtractYear, LPad
from django.utils import timezone as django_timezone
from django.utils.translation import gettext_lazy as _

from traceability.services.quantities import quantity_available

from .action_status import ActionStatus, latest_status, latest_status_at

CARBURE_ID_PREFIX = "C"
CARBURE_ID_CODE_LENGTH = 12
CARBURE_ID_ALPHABET = string.ascii_letters + string.digits


class Industry(models.TextChoices):
    H2 = "H2", "Hydrogène"
    SOLID_BIOMASS = "SB", "Biomasse solide"


def period():
    return Concat(
        ExtractYear("working_date"),
        Value("-"),
        LPad(ExtractMonth("working_date"), 2, Value("0")),
        output_field=CharField(),
    )


class ActionManager(models.Manager):
    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related(
                "holder",
                "material",
                "material__classification",
                "site",
                "parent",
                "parent__holder",
                "certificate",
                "supply_country",
            )
            .annotate(status=latest_status())
            .annotate(latest_status_at=latest_status_at())
            .annotate(period=period())
            .annotate(quantity_available=quantity_available())
            # Most recently changed status first. id keeps a page stable when two
            # statuses share a timestamp. Lots override this with order_by.
            .order_by("-latest_status_at", "-id")
        )


class Action(models.Model):
    carbure_id = models.CharField(
        verbose_name="Identifiant Carbure",
        max_length=35,
        editable=False,
        unique=True,
    )

    pos_id = models.CharField(
        verbose_name="N° de POS",
        max_length=48,
        unique=True,
        null=True,
        blank=True,
        error_messages={"unique": _("Ce N° de POS existe déjà.")},
    )

    holder = models.ForeignKey(
        "core.Entity", on_delete=models.PROTECT, verbose_name="Entité détentrice de la quantité de l'action"
    )

    industry = models.CharField(verbose_name="Filière", choices=Industry.choices, max_length=16)

    CONSUME = "CONSUME"
    VALORIZE = "VALORIZE"
    TRANSFER = "TRANSFER"
    TYPES = [(CONSUME, "CONSUME"), (VALORIZE, "VALORIZE"), (TRANSFER, "TRANSFER")]
    type = models.CharField(verbose_name="Type d'action", choices=TYPES, max_length=16)

    parent = models.ForeignKey(
        "self", verbose_name="Action parente", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )

    material = models.ForeignKey("traceability.Material", on_delete=models.PROTECT, verbose_name="Matière", null=True)

    certificate = models.ForeignKey(
        "core.GenericCertificate",
        on_delete=models.PROTECT,
        verbose_name="Certificat",
        null=True,
        blank=True,
        related_name="actions",
    )

    quantity = models.DecimalField(verbose_name="Quantité de matière", max_digits=13, decimal_places=3)

    site = models.ForeignKey("transactions.Site", on_delete=models.PROTECT, verbose_name="Site", null=True)

    shipping_date = models.DateField(verbose_name="Date d'expédition", blank=True, null=True)
    supply_country = models.ForeignKey(
        "core.Pays", on_delete=models.PROTECT, verbose_name="Pays d'approvisionnement", blank=True, null=True
    )
    shipping_distance_min = models.PositiveIntegerField(verbose_name="Distance de livraison minimale", blank=True, null=True)
    shipping_distance_max = models.PositiveIntegerField(verbose_name="Distance de livraison maximale", blank=True, null=True)

    ROAD = "ROAD"
    PIPELINE = "PIPELINE"
    RAILROAD = "RAILROAD"
    SEA = "SEA"
    SHIPPING_METHODS = [
        (ROAD, _("Transport routier")),
        (PIPELINE, _("Pipeline")),
        (RAILROAD, _("Rail")),
        (SEA, _("Transport maritime")),
    ]
    shipping_method = models.CharField(
        verbose_name="Mode de transport", choices=SHIPPING_METHODS, max_length=16, null=True, blank=True
    )

    file = models.ForeignKey(
        "core.StoredFile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actions",
        verbose_name="Fichier",
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Date de création")
    working_date = models.DateField(verbose_name="Date de référence")

    eec = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    el = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    ei = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    ep = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    etd = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    eu = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    eccs = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    esca = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)
    eccr = models.DecimalField(default=Decimal(0.0), max_digits=13, decimal_places=10)

    objects = ActionManager()
    unannotated = models.Manager()

    @staticmethod
    def annotate_actions(actions: list["Action"]) -> list["Action"]:
        """Annotate these actions and return them in the same order.

        The parent walk covers inherited fields and total emissions, and it runs
        only on the given rows. Callers paginate first: MySQL rejects LIMIT inside
        that walk. ``quantity_available`` is already on the manager queryset.
        """
        if not actions:
            return actions

        from traceability.services.inherited_fields import attach_inherited_fields
        from traceability.services.parent_chain import annotate_parent_chain

        ids = [action.pk for action in actions]
        annotated = {action.pk: action for action in annotate_parent_chain(Action.objects.filter(pk__in=ids))}
        ordered = [annotated[pk] for pk in ids]
        attach_inherited_fields(ordered)
        return ordered

    def generate_carbure_id(self):
        if not self.carbure_id:
            created_at = self.created_at or django_timezone.now()
            year = created_at.astimezone(timezone.utc).year
            code = "".join(secrets.choice(CARBURE_ID_ALPHABET) for _ in range(CARBURE_ID_CODE_LENGTH))
            self.carbure_id = f"{CARBURE_ID_PREFIX}{year}-{self.industry}-{code}"

    def save(self, *args, **kwargs):
        self.pos_id = self.pos_id or None
        self.generate_carbure_id()
        super().save(*args, **kwargs)

    @staticmethod
    @transaction.atomic
    def bulk_create(actions: list["Action"], default_status=ActionStatus.CREATED) -> QuerySet["Action"]:
        # MySQL does not return autoincrement ids from a bulk insert. Generate
        # Carbure IDs first so we can retrieve the inserted actions afterwards.
        for action in actions:
            action.pos_id = action.pos_id or None
            action.generate_carbure_id()

        Action.unannotated.bulk_create(actions)
        created_actions = Action.unannotated.filter(carbure_id__in=[action.carbure_id for action in actions])

        created_statuses = [ActionStatus(status=default_status, action=action) for action in created_actions]
        ActionStatus.objects.bulk_create(created_statuses)

        return created_actions

    class Meta:
        db_table = "action"
        verbose_name = "Action"
        verbose_name_plural = "Actions"
        # The list order is the manager's, on latest_status_at. Meta.ordering
        # cannot name that annotation, and a second order would fight it.
        ordering = []
        indexes = [
            # Years and date ordering always filter by industry and type.
            models.Index(fields=["industry", "type", "working_date"], name="action_industry_type_date"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="action_quantity_positive"),
            models.CheckConstraint(
                condition=(
                    Q(shipping_distance_min__isnull=True)
                    | Q(shipping_distance_max__isnull=True)
                    | Q(shipping_distance_min__lte=models.F("shipping_distance_max"))
                ),
                name="action_shipping_distance_min_lte_max",
            ),
        ]
