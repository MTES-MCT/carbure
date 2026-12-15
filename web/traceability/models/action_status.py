from django.db import models
from django.db.models import OuterRef, Subquery


class ActionStatus(models.Model):
    # Status of an action (can also be null = no workflow status yet)
    CREATED = "CREATED"
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    BLOCKED = "BLOCKED"
    DELETED = "DELETED"
    STATUSES = [
        (CREATED, CREATED),
        (PENDING, PENDING),
        (ACCEPTED, ACCEPTED),
        (REJECTED, REJECTED),
        (BLOCKED, BLOCKED),
        (DELETED, DELETED),
    ]

    # Shared lifecycle; handlers restrict target statuses and who may assign them.
    TRANSITIONS = (
        (CREATED, DELETED),
        (PENDING, ACCEPTED),
        (PENDING, REJECTED),
        (PENDING, BLOCKED),
        (PENDING, DELETED),
        (REJECTED, DELETED),
    )

    status = models.CharField(choices=STATUSES, max_length=16, verbose_name="Statut")
    created_at = models.DateTimeField(auto_now_add=True)
    action = models.ForeignKey(
        "traceability.Action", on_delete=models.CASCADE, related_name="action_statuses", verbose_name="Action"
    )

    @classmethod
    def can_transition(cls, from_status: str, to_status: str) -> bool:
        return (from_status, to_status) in cls.TRANSITIONS

    class Meta:
        db_table = "action_status"
        verbose_name = "Statut d'action"
        verbose_name_plural = "Statuts d'action"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["action", "-created_at", "-id"], name="action_status_latest"),
        ]


def _latest_status_row():
    """The current status row: newest timestamp, then highest id."""
    return ActionStatus.objects.filter(action=OuterRef("id")).order_by("-created_at", "-id")


def latest_status():
    """Subquery for an action's current status code."""
    return Subquery(_latest_status_row().values("status")[:1])


def latest_status_at():
    """When that status was recorded. Lists sort on this date, not on the status code."""
    return Subquery(_latest_status_row().values("created_at")[:1])
