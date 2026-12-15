from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import TestCase
from openpyxl import Workbook

from core.models import Entity
from tiruert.models import FossilFuel, MacFossilFuel
from tiruert.services.mac_fossil_fuel_import import MacFossilFuelImportService


class MacFossilFuelImportTest(TestCase):
    headers = ["Date de début", "Date de fin", "SIREN", "Nomenclature", "CANA", "Volume", "Unité", "Flux ETS2"]

    def setUp(self):
        self.operator = Entity.objects.create(
            name="MAC operator", registration_id="012345678", entity_type=Entity.OPERATOR, is_tiruert_liable=True
        )
        self.fuel = FossilFuel.objects.create(label="Gazole carburant", nomenclature="Gazole carburant")
        self.service = MacFossilFuelImportService()

    def row(self, **changes):
        row = dict(
            zip(
                self.headers,
                [
                    "2026-01-01",
                    "2026-01-31",
                    self.operator.registration_id,
                    "2710194221",
                    "U821",
                    1.25,
                    "HLT",
                    self.fuel.label,
                ],
            )
        )
        return row | changes

    def workbook(self, rows, headers=None):
        headers = self.headers if headers is None else headers
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "donnees"
        sheet.append(headers)
        for row in rows:
            sheet.append([row.get(header) for header in headers])
        output = BytesIO()
        workbook.save(output)
        workbook.close()
        output.seek(0)
        return output

    def existing_mac(self, year=2026):
        return MacFossilFuel.objects.create(
            operator=self.operator,
            fuel=self.fuel,
            volume=500,
            year=year,
            period=year * 100 + 1,
            start_date=date(year, 1, 1),
            end_date=date(year, 1, 31),
        )

    def test_default_and_unfiltered_managers_scope_macs(self):
        """Default and reverse managers expose IRICC MACs; all_objects preserves the complete dataset."""
        excluded = self.existing_mac()
        eligible_fuel = FossilFuel.objects.create(label="Eligible", nomenclature="Eligible", iricc_liable=True)
        eligible = MacFossilFuel.objects.create(
            operator=self.operator,
            fuel=eligible_fuel,
            volume=100,
            year=2026,
            period=202601,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
        )
        self.assertEqual(list(MacFossilFuel.objects.values_list("pk", flat=True)), [eligible.pk])
        self.assertCountEqual(
            MacFossilFuel.all_objects.values_list("pk", flat=True),
            [eligible.pk, excluded.pk],
        )
        self.assertEqual(list(self.operator.fossil_fuel_mac.values_list("pk", flat=True)), [eligible.pk])
        self.assertCountEqual(
            self.operator.fossil_fuel_mac(manager="all_objects").values_list("pk", flat=True), [eligible.pk, excluded.pk]
        )

    def test_entity_cascade_deletes_non_iricc_macs(self):
        """Cascade deletion must still find MACs hidden by the default manager."""
        excluded = self.existing_mac()
        self.operator.delete()
        self.assertFalse(MacFossilFuel.all_objects.filter(pk=excluded.pk).exists())

    def test_aggregate_convert_and_keep_units_separate(self):
        """Merge nomenclatures resolving to one fuel, without adding DTN to liters."""
        FossilFuel.objects.create(label="B30", nomenclature="B30")
        result = self.service.import_file(
            self.workbook(
                [
                    self.row(Nomenclature="2710201121", CANA="U118", Volume=1.25),
                    self.row(Nomenclature=2710201129, CANA="U118", Volume=2.5),
                    self.row(Nomenclature="2710201121", CANA="U118", Volume=4, Unité="DTN"),
                ]
            )
        )
        self.assertEqual(result.year, 2026)
        macs = list(MacFossilFuel.all_objects.all())
        self.assertCountEqual(
            [(mac.unit, mac.volume, mac.fuel.label) for mac in macs], [("L", 375, "B30"), ("kg", 400, "B30")]
        )
        self.assertTrue(all(mac.operator_id == self.operator.pk and mac.unknown_siren == "" for mac in macs))
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.is_tiruert_liable)

    def test_quarter_is_assigned_to_end_month_and_negative_rows_are_excluded(self):
        """Use the end month and exclude negative corrections rather than subtracting them."""
        result = self.service.import_file(
            self.workbook(
                [
                    self.row(**{"Date de fin": "2026-03-31", "Volume": 2}),
                    self.row(**{"Date de début": date(2026, 3, 1), "Date de fin": date(2026, 3, 31), "Volume": 3}),
                    self.row(Volume=-10, **{"Flux ETS2": "Ignored negative fuel"}),
                ]
            )
        )
        mac = MacFossilFuel.all_objects.get()
        self.assertEqual((mac.period, mac.year, mac.volume), (202603, 2026, 500))
        self.assertEqual((mac.start_date, mac.end_date), (date(2026, 1, 1), date(2026, 3, 31)))
        self.assertEqual(result.excluded_negative_rows, 1)

    def test_unknown_sirens_are_preserved_without_creating_entities(self):
        """Keep separate totals for unknown SIRENs, including leading zeroes."""
        self.service.import_file(
            self.workbook(
                [
                    self.row(SIREN="098765432", Volume=1),
                    self.row(SIREN="098765432", Volume=2),
                    self.row(SIREN="098765431", Volume=4),
                    self.row(SIREN=12345678, Volume=5),
                ]
            )
        )
        unknown = MacFossilFuel.all_objects.filter(operator__isnull=True).order_by("unknown_siren")
        self.assertEqual([(mac.unknown_siren, mac.volume) for mac in unknown], [("098765431", 400), ("098765432", 300)])
        self.assertEqual(MacFossilFuel.all_objects.get(operator=self.operator).volume, 500)
        self.assertEqual(Entity.objects.count(), 1)

    def test_flux_normalization_and_railway_alias(self):
        """Strip both GNR prefix variants and map railway regularizations."""
        fuel = FossilFuel.objects.create(label="GNR ferroviaire", nomenclature="GNR ferroviaire")
        self.service.import_file(
            self.workbook(
                [
                    self.row(**{"Flux ETS2": "Gazole non routier carburant - GNR ferroviaire "}),
                    self.row(**{"Flux ETS2": "Gazole non routier carburant – GNR ferroviaire "}),
                    self.row(**{"Flux ETS2": "Régularisation GNR ferroviaire"}),
                ]
            )
        )
        mac = MacFossilFuel.all_objects.get()
        self.assertEqual((mac.fuel_id, mac.volume), (fuel.pk, 375))

    def test_missing_cana_uses_flux_and_unrelated_columns_are_ignored(self):
        """Rows without a matching rule use Flux ETS2, even when CANA is empty."""
        self.service.import_file(
            self.workbook(
                [self.row(CANA=None), {"Ignored": "not a MAC"}],
                headers=self.headers + ["Ignored"],
            )
        )
        self.assertEqual(MacFossilFuel.all_objects.get().volume, 125)

    def test_all_nomenclature_cana_overrides(self):
        """Apply every supplied rule, with substring matching for nomenclatures."""
        rules = [
            ("38260010", "U191", "B100"),
            ("2710201121", "U118", "B30"),
            ("2710201129", "U118", "B30"),
            ("3824999266", "U152", "E85"),
            ("2207200011", "U819", "ED95"),
            ("2207200019", "U819", "ED95"),
            ("2207200030", "U820", "ED95"),
            ("2710194221", "U118", "Gazole routier XTL"),
            ("2710194221", "U173", "GNR XTL"),
            ("2710124510", "U172", "E10"),
            ("2710124590", "U172", "E10"),
        ]
        for label in {rule[2] for rule in rules}:
            FossilFuel.objects.create(label=label, nomenclature=label)
        for code, cana, expected in rules:
            with self.subTest(code=code, cana=cana):
                result = self.service.prepare(self.workbook([self.row(Nomenclature=code, CANA=cana)]))
                self.assertEqual(result.macs[0].fuel_id, FossilFuel.objects.get(label=expected).pk)

    def test_replace_only_target_year_and_reimport_is_idempotent(self):
        """Replace the entire target year, including unknown SIRENs, while preserving other years."""
        previous = self.existing_mac(year=2025)
        old = self.existing_mac()
        eligible_fuel = FossilFuel.objects.create(label="Eligible", nomenclature="Eligible", iricc_liable=True)
        old_eligible = MacFossilFuel.objects.create(
            operator=self.operator,
            fuel=eligible_fuel,
            volume=25,
            period=202601,
            year=2026,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
        )
        MacFossilFuel.objects.create(
            operator=None,
            unknown_siren="098765432",
            fuel=self.fuel,
            volume=10,
            period=202602,
            year=2026,
            start_date=date(2026, 2, 1),
            end_date=date(2026, 2, 28),
        )
        for volume in [2, 3]:
            self.service.import_file(self.workbook([self.row(Volume=volume)]), force=volume == 2)
            self.assertEqual(MacFossilFuel.all_objects.filter(year=2026).count(), 1)
            self.assertEqual(MacFossilFuel.all_objects.get(year=2026).volume, volume * 100)
        self.assertFalse(MacFossilFuel.all_objects.filter(pk=old.pk).exists())
        self.assertFalse(MacFossilFuel.all_objects.filter(pk=old_eligible.pk).exists())
        self.assertTrue(MacFossilFuel.all_objects.filter(pk=previous.pk).exists())

    def test_invalid_file_never_deletes_existing_data(self):
        """Reject mixed years, invalid dates, unknown references and invalid amounts before deletion."""
        old = self.existing_mac()
        invalid_rows = [
            self.row(**{"Date de début": "2025-12-01", "Date de fin": "2026-01-31"}),
            self.row(**{"Date de début": "2027-01-01", "Date de fin": "2027-01-31", "Volume": -1}),
            self.row(**{"Date de début": "2026-02-01"}),
            self.row(**{"Date de début": "not a date"}),
            self.row(Unité="KG"),
            self.row(SIREN="invalid"),
            self.row(Volume="NaN"),
            self.row(Volume="Infinity"),
            self.row(Volume=None),
            self.row(**{"Flux ETS2": "Missing fuel"}),
        ]
        for invalid in invalid_rows:
            with self.subTest(row=invalid):
                with self.assertRaises(ValueError):
                    self.service.import_file(self.workbook([self.row(), invalid]))
                self.assertEqual(MacFossilFuel.all_objects.get(pk=old.pk).volume, 500)
                self.assertEqual(MacFossilFuel.all_objects.count(), 1)

    def test_empty_files_and_missing_or_duplicate_headers_are_rejected(self):
        """Never clear a year based on an empty or malformed workbook."""
        self.existing_mac()
        for rows, headers in [
            ([], self.headers),
            ([self.row()], self.headers[:-1]),
            ([self.row()], self.headers + ["Volume"]),
        ]:
            with self.subTest(headers=headers, rows=rows):
                with self.assertRaises(ValueError):
                    self.service.import_file(self.workbook(rows, headers))
        self.assertEqual(MacFossilFuel.all_objects.count(), 1)

    def test_duplicate_operator_sirens_prevent_replacement_even_with_force(self):
        """Report every ambiguous liable SIREN and preserve existing MACs, even with force."""
        rows = [self.row(), self.row(SIREN="098765432")]
        for index, siren in enumerate([self.operator.registration_id, "098765432", "098765432"]):
            Entity.objects.create(
                name=f"Duplicate {index}", registration_id=siren, entity_type=Entity.OPERATOR, is_tiruert_liable=True
            )
        existing = self.existing_mac()
        for force in [False, True]:
            with self.subTest(force=force):
                with self.assertRaisesRegex(ValueError, "012345678, 098765432"):
                    self.service.import_file(self.workbook(rows), force=force)
                self.assertEqual(MacFossilFuel.all_objects.get(pk=existing.pk).volume, 500)
                self.assertEqual(MacFossilFuel.all_objects.count(), 1)

    def test_duplicate_fuel_labels_are_rejected(self):
        """Reject ambiguous fuel labels before writing."""
        FossilFuel.objects.create(label=self.fuel.label, nomenclature="duplicate")
        with self.assertRaisesRegex(ValueError, "carburant"):
            self.service.prepare(self.workbook([self.row()]))

    def test_only_liable_operators_are_matched_by_siren(self):
        """Non-liable operators neither make a SIREN ambiguous nor receive MACs."""
        for index, siren in enumerate([self.operator.registration_id, "098765432", "098765432"]):
            Entity.objects.create(
                name=f"Non-liable {index}", registration_id=siren, entity_type=Entity.OPERATOR, is_tiruert_liable=False
            )
        self.service.import_file(self.workbook([self.row(), self.row(SIREN="098765432")]))
        self.assertEqual(MacFossilFuel.all_objects.get(operator=self.operator).volume, 125)
        self.assertEqual(MacFossilFuel.all_objects.get(operator__isnull=True).unknown_siren, "098765432")

    def test_smaller_aggregated_import_is_rejected_before_deletion(self):
        """Count aggregated MACs, including non-IRICC MACs, rather than Excel rows or other years."""
        self.existing_mac(year=2025)
        self.service.import_file(self.workbook([self.row(), self.row(SIREN="098765432")]))
        before = list(MacFossilFuel.all_objects.order_by("pk").values())
        for rows in [[self.row(), self.row(), self.row()], [self.row(Volume=-1)]]:
            for prepare in [self.service.prepare, self.service.import_file]:
                with self.subTest(rows=rows, method=prepare.__name__):
                    with self.assertRaisesRegex(ValueError, "2026.*MAC.*2.*--force"):
                        prepare(self.workbook(rows))
                    self.assertEqual(list(MacFossilFuel.all_objects.order_by("pk").values()), before)

    def test_force_allows_replacing_year_with_no_remaining_macs(self):
        """Only force may clear a populated year when all input volumes are negative."""
        previous = self.existing_mac(year=2025)
        self.existing_mac()
        self.service.import_file(self.workbook([self.row(Volume=-1)]), force=True)
        self.assertFalse(MacFossilFuel.all_objects.filter(year=2026).exists())
        self.assertTrue(MacFossilFuel.all_objects.filter(pk=previous.pk).exists())

    def test_only_operators_are_matched_by_siren(self):
        """Other entity types neither make an operator ambiguous nor receive MACs."""
        Entity.objects.create(name="Airline", registration_id=self.operator.registration_id, entity_type=Entity.AIRLINE)
        Entity.objects.create(name="Other airline", registration_id="098765432", entity_type=Entity.AIRLINE)
        self.service.import_file(self.workbook([self.row(), self.row(SIREN="098765432")]))
        self.assertEqual(MacFossilFuel.all_objects.get(operator=self.operator).volume, 125)
        self.assertEqual(MacFossilFuel.all_objects.get(operator__isnull=True).unknown_siren, "098765432")

    def test_insertion_failure_rolls_back_year_deletion(self):
        """Deletion and bulk insertion form a single atomic replacement."""
        old = self.existing_mac()
        with patch.object(MacFossilFuel.all_objects, "bulk_create", side_effect=DatabaseError("Insertion failed")):
            with self.assertRaises(DatabaseError):
                self.service.import_file(self.workbook([self.row()]))
        self.assertEqual(MacFossilFuel.all_objects.get(pk=old.pk).volume, 500)

    def test_command_dry_run_validates_without_writing(self):
        """The local-file command supports non-destructive validation of a real workbook."""
        old = self.existing_mac()
        FossilFuel.objects.create(label="IRICC fuel", nomenclature="IRICC fuel", iricc_liable=True)
        FossilFuel.objects.create(label="Other fuel", nomenclature="Other fuel")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "mac.xlsx"
            path.write_bytes(
                self.workbook(
                    [
                        self.row(SIREN="098765432", **{"Flux ETS2": "IRICC fuel"}),
                        self.row(**{"Flux ETS2": "Other fuel"}),
                    ]
                ).getvalue()
            )
            output = StringIO()
            warning = StringIO()
            call_command("import_fossil_fuel_mac", str(path), dry_run=True, stdout=output, stderr=warning)
            self.assertIn("2026", output.getvalue())
            self.assertIn("1 MAC IRICC-eligible", output.getvalue())
            self.assertIn("1 MAC IRICC-eligible avec SIREN inconnu", output.getvalue())
            self.assertEqual(warning.getvalue(), "")
            self.assertEqual(MacFossilFuel.all_objects.get(pk=old.pk).volume, 500)
            call_command("import_fossil_fuel_mac", str(path), stdout=StringIO(), stderr=warning)
            self.assertEqual(MacFossilFuel.all_objects.filter(year=2026).count(), 2)
            self.assertEqual(warning.getvalue(), "")
            with self.assertRaises(CommandError):
                call_command("import_fossil_fuel_mac", str(path.with_name("missing.xlsx")))

    def test_command_count_guard_and_force_apply_to_dry_run(self):
        """Dry-run and import enforce the same count guard; force only bypasses that guard."""
        self.service.import_file(self.workbook([self.row(), self.row(SIREN="098765432")]))
        before = list(MacFossilFuel.all_objects.order_by("pk").values())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "mac.xlsx"
            path.write_bytes(self.workbook([self.row()]).getvalue())
            for dry_run in [True, False]:
                with self.subTest(dry_run=dry_run):
                    with self.assertRaisesRegex(CommandError, "--force"):
                        call_command("import_fossil_fuel_mac", str(path), dry_run=dry_run, stdout=StringIO())
                    self.assertEqual(list(MacFossilFuel.all_objects.order_by("pk").values()), before)
            call_command("import_fossil_fuel_mac", str(path), dry_run=True, force=True, stdout=StringIO())
            self.assertEqual(list(MacFossilFuel.all_objects.order_by("pk").values()), before)
            call_command("import_fossil_fuel_mac", str(path), force=True, stdout=StringIO())
            self.assertEqual(MacFossilFuel.all_objects.filter(year=2026).count(), 1)

    def test_command_rejects_ambiguous_sirens_in_dry_run_and_import(self):
        """Force never bypasses ambiguous SIRENs, including during dry-run."""
        existing = self.existing_mac()
        Entity.objects.create(
            name="Duplicate",
            registration_id=self.operator.registration_id,
            entity_type=Entity.OPERATOR,
            is_tiruert_liable=True,
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "mac.xlsx"
            path.write_bytes(self.workbook([self.row()]).getvalue())
            for dry_run in [True, False]:
                for force in [True, False]:
                    with self.subTest(dry_run=dry_run, force=force):
                        with self.assertRaisesRegex(CommandError, self.operator.registration_id):
                            call_command(
                                "import_fossil_fuel_mac", str(path), dry_run=dry_run, force=force, stdout=StringIO()
                            )
                        self.assertEqual(MacFossilFuel.all_objects.get(pk=existing.pk).volume, 500)
