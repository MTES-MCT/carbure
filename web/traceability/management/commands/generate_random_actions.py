"""Generate action trees to stress recursive queries, filters, and annotations.

Usage:
    uv run python web/manage.py generate_random_actions 100000
    uv run python web/manage.py generate_random_actions 100000 --industry H2 --holder-id 42 --max-depth 20

Reuses existing entities, materials, and sites; skips business validation.
Defaults: random industry per action, max depth 10, batch size 1000 (--batch-size).
"""

import random
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import Entity
from traceability.models import Action, ActionStatus, Industry, Material
from transactions.models import Site


class Command(BaseCommand):
    help = "Generate random action trees for local query stress testing (without business validation)."

    def add_arguments(self, parser):
        parser.add_argument("count", type=int, help="Total number of actions to create, including parents.")
        parser.add_argument("--industry", choices=Industry.values, help="Omit to pick a random industry for each action.")
        parser.add_argument("--holder-id", type=int, help="Assign all actions to this existing entity.")
        parser.add_argument("--max-depth", type=int, default=10, help="Maximum number of parent links per chain.")
        parser.add_argument("--batch-size", type=int, default=1000)

    def handle(self, *args, **options):
        count, max_depth = options["count"], options["max_depth"]

        if count <= 0 or max_depth < 0 or options["batch_size"] <= 0:
            raise CommandError("count and --batch-size must be positive; --max-depth must be nonnegative.")

        holders = Entity.objects.all()
        if options["holder_id"] is not None:
            holders = holders.filter(pk=options["holder_id"])

        holder_ids = list(holders.values_list("id", flat=True))
        if not holder_ids:
            raise CommandError("No entities found. Create an entity or choose an existing --holder-id.")

        material_ids = list(Material.objects.values_list("id", flat=True)) or [None]
        site_ids = list(Site.objects.values_list("id", flat=True)) or [None]
        statuses = [status for status, _ in ActionStatus.STATUSES]
        today = timezone.localdate()

        # Even small runs should contain several levels, rather than one batch of roots.
        batch_size = min(options["batch_size"], max(1, count // (max_depth + 1)))
        parent_ids = []
        created = 0
        level = 0

        while created < count:
            if level % (max_depth + 1) == 0:
                parent_ids = []

            actions = []
            for _ in range(min(batch_size, count - created)):
                parent_id = random.choice(parent_ids) if parent_ids and random.random() < 0.9 else None
                working_date = today - timedelta(days=random.randint(0, 730))

                actions.append(
                    Action(
                        parent_id=parent_id,
                        pos_id=f"SEED-{uuid4().hex}" if random.random() < 0.5 else None,
                        holder_id=random.choice(holder_ids),
                        industry=options["industry"] or random.choice(Industry.values),
                        type=random.choice(Action.TYPES)[0],
                        material_id=random.choice(material_ids) if not parent_id or random.random() < 0.3 else None,
                        site_id=random.choice(site_ids),
                        quantity=Decimal(random.randint(1, 100_000_000)) / 1000,
                        working_date=working_date,
                        shipping_date=working_date,
                        shipping_distance_max=random.randint(1, 10_000),
                        shipping_method=random.choice(Action.SHIPPING_METHODS)[0],
                        eec=Decimal(random.randint(0, 20_000)) / 1000,
                        el=Decimal(random.randint(0, 20_000)) / 1000,
                        ei=Decimal(random.randint(0, 20_000)) / 1000,
                        ep=Decimal(random.randint(0, 20_000)) / 1000,
                        etd=Decimal(random.randint(0, 20_000)) / 1000,
                        eu=Decimal(random.randint(0, 20_000)) / 1000,
                        eccs=Decimal(random.randint(0, 20_000)) / 1000,
                        esca=Decimal(random.randint(0, 20_000)) / 1000,
                        eccr=Decimal(random.randint(0, 20_000)) / 1000,
                    )
                )

            # This helper generates unique Carbure IDs and retrieves PKs on MySQL.
            saved = list(Action.bulk_create(actions))

            ActionStatus.objects.bulk_create(
                [
                    ActionStatus(action=action, status=random.choice(statuses))
                    for action in saved
                    for _ in range(random.randint(1, 3))
                ]
            )

            parent_ids = [action.pk for action in saved]
            created += len(saved)
            level += 1

            if options["verbosity"] >= 1:
                self.stdout.write(f"Created {created}/{count} actions.")

        industry = options["industry"] or "mixed"
        self.stdout.write(self.style.SUCCESS(f"Created {count} random actions (industry: {industry})."))
