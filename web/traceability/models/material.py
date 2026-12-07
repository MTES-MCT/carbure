from django.db import models
from django.db.models import Q

ADEME_CHOICES = {
    "3A-BFVD": "3A-BFVD - Déchets de bois non dangereux rubrique réglementaire 2910-A ICPE",
    "3B-BFVD": "3B-BFVD - Déchets de bois non dangereux rubrique réglementaire 2910-B ICPE (1)",
    "3C-BFVD": "3C-BFVD - Déchets de bois non dangereux rubrique réglementaire 2771 ICPE (2)",
    "3D-BFVD": "3D-BFVD - Déchets de bois dangereux rubrique réglementaire 2770 ICPE",
    "1A-PFA": "1A-PFA - Plaquettes forestières",
    "1B-PFA": "1B-PFA - Plaquettes bocagères ou agroforestières",
    "1C-PFA": "1C-PFA - Plaquettes paysagères ligneuses résiduelles",
    "4A-GR": "4A-GR - Granulés bois",
    "4B-GR": "4B-GR - Granulés d’origine agricole",
    "4C-GR": "4C-GR - Granulés bois traités thermiquement",
    "2A-CIB": "2A-CIB - Écorces",
    "2B-CIB": "2B-CIB - Plaquettes Produits Connexes de Scierie (PCS)",
}


class ActiveMaterialManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)


class Material(models.Model):
    objects = models.Manager()
    active = ActiveMaterialManager()

    is_active = models.BooleanField(verbose_name="Active", default=True)

    code = models.CharField(verbose_name="Code", max_length=16, unique=True)
    name = models.CharField(verbose_name="Nom", max_length=128, unique=True)
    description = models.CharField(verbose_name="Description", max_length=512, blank=True, default="")

    lhv = models.DecimalField(
        verbose_name="PCI (MJ/kg)",
        max_digits=12,
        decimal_places=6,
        null=True,
        blank=True,
    )
    density = models.DecimalField(
        verbose_name="Masse volumique (kg/l)",
        max_digits=12,
        decimal_places=6,
        null=True,
        blank=True,
    )

    # Duplicated from Entity.UNIT_CHOICE: sharing is impractical (different contexts).
    L = "l"
    KG = "kg"
    MJ = "MJ"
    MATERIAL_UNIT_CHOICE = ((L, "litres"), (KG, "kg"), (MJ, "MJ"))
    unit = models.CharField(verbose_name="Unité", choices=MATERIAL_UNIT_CHOICE, max_length=8)

    classification = models.ForeignKey(
        "feedstocks.Classification",
        verbose_name="Classification",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    is_waste_or_residue = models.BooleanField(verbose_name="Déchet ou résidu", default=False)

    ademe_code = models.CharField(
        verbose_name="Référentiel ADEME", max_length=128, choices=ADEME_CHOICES, blank=True, default=""
    )

    class Meta:
        db_table = "material"
        verbose_name = "Matière"
        verbose_name_plural = "Matières"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ademe__in=("", *ADEME_CHOICES)),
                name="material_ademe_valid_code",
            ),
            models.CheckConstraint(
                condition=Q(lhv__isnull=True) | Q(lhv__gt=0),
                name="material_lhv_null_or_positive",
            ),
            models.CheckConstraint(
                condition=Q(density__isnull=True) | Q(density__gt=0),
                name="material_density_null_or_positive",
            ),
        ]
