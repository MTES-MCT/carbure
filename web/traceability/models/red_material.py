from django.db import models


class RedMaterial(models.Model):
    code = models.CharField(verbose_name="Code", max_length=255, unique=True)

    def __str__(self):
        return self.code

    class Meta:
        db_table = "red_material"
        verbose_name = "Matière RED"
        verbose_name_plural = "Matières RED"
