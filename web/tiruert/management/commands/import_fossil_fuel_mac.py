from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from django.core.management.base import BaseCommand, CommandError
from openpyxl.utils.exceptions import InvalidFileException

from tiruert.services.mac_fossil_fuel_import import MacFossilFuelImportService


class Command(BaseCommand):
    help = """
    Replace one year of fossil fuel MACs from the first sheet of a local Excel file.
    Periods use the end month; negative volumes are excluded. Use --dry-run to validate without writing.

    Command: python web/manage.py import_fossil_fuel_mac <filepath> [--dry-run]
    """

    def add_arguments(self, parser):
        parser.add_argument("filepath", type=Path, help="Local Excel file containing the complete MAC year.")
        parser.add_argument("--dry-run", action="store_true", help="Validate and aggregate without modifying the database.")

    def handle(self, *args, **options):
        service = MacFossilFuelImportService()
        try:
            if options["dry_run"]:
                result = service.prepare(options["filepath"])
            else:
                result = service.import_file(options["filepath"])
        except (OSError, ValueError, InvalidFileException, BadZipFile, ParseError) as error:
            raise CommandError(str(error)) from error

        action = "Validation sans écriture" if options["dry_run"] else "Import terminé"
        unknown = sum(mac.operator_id is None for mac in result.macs)
        iricc_macs = [mac for mac in result.macs if mac.fuel.iricc_liable]
        iricc_unknown = sum(mac.operator_id is None for mac in iricc_macs)
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} — année {result.year} : {len(result.macs)} MAC, "
                f"{unknown} MAC avec SIREN inconnu, "
                f"{len(iricc_macs)} MAC IRICC-eligible, "
                f"{iricc_unknown} MAC IRICC-eligible avec SIREN inconnu, "
                f"{result.excluded_negative_rows} lignes négatives exclues."
            )
        )
        self.stderr.write(
            self.style.WARNING(
                "SIREN ignorés car associés à plusieurs opérateurs : "
                f"{', '.join(result.duplicate_sirens) if result.duplicate_sirens else 'aucun'}."
            )
        )
