from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection


class Command(BaseCommand):
    requires_system_checks = []

    def handle(self, *args, **options):
        try:
            with connection.cursor() as cursor:
                cursor.execute("ALTER DATABASE CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
        except DatabaseError as exc:
            raise CommandError(f"Failed to set database collation: {exc}") from exc
        self.stdout.write(self.style.SUCCESS("Database default collation set to utf8mb4_0900_ai_ci."))
