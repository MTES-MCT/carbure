from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import BinaryIO

from django.db import transaction
from openpyxl import load_workbook

from core.models import Entity
from tiruert.models import FossilFuel, MacFossilFuel

# The following fuels (B100, B30, ...)) are not present by their name in the ISOPE file
# so we retrieve them using these rules based on 'Nomenclature' and 'CANA' columns.
CARBURE_RULES = [
    ("38260010", "U191", "B100"),
    ("2710201121", "U118", "B30"),
    ("2710201129", "U118", "B30"),
    ("3824999266", "U152", "E85"),
    ("2207200011", "U819", "ED95"),
    ("2207200019", "U819", "ED95"),
    ("2207200030", "U820", "ED95"),
    ("27101942", "U118", "Gazole routier XTL"),
    ("27101942", "U173", "GNR XTL"),
    ("2710124510", "U172", "E10"),
    ("2710124590", "U172", "E10"),
]


@dataclass
class MacAggregate:
    siren: str
    period: int
    fuel_label: str
    unit: str
    volume: Decimal
    start_date: date
    end_date: date


@dataclass
class MacImportResult:
    year: int
    macs: list[MacFossilFuel]
    excluded_negative_rows: int


class MacFossilFuelImportService:
    COLUMNS = ("Date de début", "Date de fin", "SIREN", "Nomenclature", "CANA", "Volume", "Unité", "Flux ETS2")

    def prepare(self, filepath: str | Path | BinaryIO, *, force: bool = False) -> MacImportResult:
        workbook = load_workbook(filepath, read_only=True, data_only=True)
        try:
            rows = workbook.worksheets[0].iter_rows(values_only=True)
            headers = [self._text(value) for value in next(rows, ())]
            missing = set(self.COLUMNS) - set(headers)
            if missing:
                raise ValueError(f"Colonnes manquantes : {', '.join(sorted(missing))}")
            if any(headers.count(column) > 1 for column in self.COLUMNS):
                raise ValueError("Le fichier contient des colonnes obligatoires en double.")
            positions = {column: headers.index(column) for column in self.COLUMNS}
            aggregates: dict[tuple[str, int, str, str], MacAggregate] = {}
            years: set[int] = set()
            excluded_negative_rows = 0

            for line, values in enumerate(rows, start=2):
                row = {column: values[position] for column, position in positions.items()}
                if all(value in (None, "") for value in row.values()):
                    continue
                try:
                    start_date = self._date(row["Date de début"])
                    end_date = self._date(row["Date de fin"])
                    years.update((start_date.year, end_date.year))
                    if len(years) > 1:
                        raise ValueError("Le fichier contient plusieurs années.")
                    if start_date > end_date:
                        raise ValueError("La date de début est postérieure à la date de fin.")
                    volume = self._volume(row["Volume"])
                    if volume < 0:
                        excluded_negative_rows += 1
                        continue

                    unit = self._text(row["Unité"])
                    if unit == "HLT":
                        volume *= 100
                        unit = "L"
                    elif unit == "DTN":
                        volume *= 100
                        unit = "kg"
                    else:
                        raise ValueError(f"Unité non prise en charge : {unit!r}.")

                    siren = self._text(row["SIREN"])
                    if isinstance(row["SIREN"], (int, float)):
                        siren = siren.zfill(9)
                    if len(siren) != 9 or not siren.isascii() or not siren.isdigit():
                        raise ValueError("Le SIREN doit contenir 9 chiffres.")
                    fuel_label = self._fuel_label(row)
                    period = end_date.year * 100 + end_date.month
                    key = (siren, period, fuel_label, unit)
                    if key not in aggregates:
                        aggregates[key] = MacAggregate(siren, period, fuel_label, unit, volume, start_date, end_date)
                    else:
                        aggregate = aggregates[key]
                        aggregate.volume += volume
                        aggregate.start_date = min(aggregate.start_date, start_date)
                        aggregate.end_date = max(aggregate.end_date, end_date)
                except ValueError as error:
                    raise ValueError(f"Ligne {line} : {error}") from error
        finally:
            workbook.close()

        if not years:
            raise ValueError("Le fichier ne contient aucune année.")
        year = next(iter(years))
        macs = self._resolve(list(aggregates.values()))
        existing_count = MacFossilFuel.all_objects.filter(year=year).count()
        if not force and len(macs) < existing_count:
            raise ValueError(
                f"Import refusé pour {year} : {len(macs)} MAC après agrégation contre {existing_count} en base. "
                "Utilisez --force pour autoriser cette diminution."
            )
        return MacImportResult(
            year=year,
            macs=macs,
            excluded_negative_rows=excluded_negative_rows,
        )

    def import_file(self, filepath: str | Path | BinaryIO, *, force: bool = False) -> MacImportResult:
        with transaction.atomic():
            result = self.prepare(filepath, force=force)
            MacFossilFuel.all_objects.filter(year=result.year).delete()
            MacFossilFuel.all_objects.bulk_create(result.macs, batch_size=1000)
        return result

    @staticmethod
    def _text(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value).strip()

    @staticmethod
    def _date(value: object) -> date:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.strip()).date()
            except ValueError as error:
                raise ValueError(f"Date invalide : {value!r}.") from error
        raise ValueError("Date absente ou invalide.")

    @staticmethod
    def _volume(value: object) -> Decimal:
        try:
            volume = Decimal(str(value))
        except InvalidOperation as error:
            raise ValueError("Volume absent ou invalide.") from error
        if not volume.is_finite():
            raise ValueError("Le volume doit être fini.")
        return volume

    def _fuel_label(self, row: dict[str, object]) -> str:
        nomenclature = self._text(row["Nomenclature"])
        cana = self._text(row["CANA"])
        for code, expected_cana, label in CARBURE_RULES:
            if code in nomenclature and cana == expected_cana:
                return label
        label = self._text(row["Flux ETS2"])
        for prefix in ("Gazole non routier carburant - ", "Gazole non routier carburant – "):
            label = label.replace(prefix, "")
        label = label.strip()
        if not label:
            raise ValueError("Flux ETS2 absent.")
        if label == "Régularisation GNR ferroviaire":
            return "GNR ferroviaire"
        return label

    def _resolve(self, aggregates: list[MacAggregate]) -> list[MacFossilFuel]:
        labels = {aggregate.fuel_label for aggregate in aggregates}
        fuels: dict[str, FossilFuel] = {}
        for fuel in FossilFuel.objects.filter(label__in=labels):
            if fuel.label in fuels:
                raise ValueError(f"Plusieurs carburants correspondent au libellé {fuel.label!r}.")
            fuels[fuel.label] = fuel
        missing = labels - fuels.keys()
        if missing:
            raise ValueError(f"Libellés de carburant inconnus : {', '.join(sorted(missing))}")

        sirens = {aggregate.siren for aggregate in aggregates}
        entities: dict[str, int] = {}
        duplicate_sirens = set()
        for siren, entity_id in Entity.objects.filter(
            registration_id__in=sirens, entity_type=Entity.OPERATOR, is_tiruert_liable=True
        ).values_list("registration_id", "pk"):
            if siren in entities:
                duplicate_sirens.add(siren)
            entities[siren] = entity_id
        if duplicate_sirens:
            raise ValueError(
                "SIREN ambigus associés à plusieurs opérateurs assujettis à la TIRUERT : "
                f"{', '.join(sorted(duplicate_sirens))}."
            )

        macs = []
        for aggregate in aggregates:
            volume = round(float(aggregate.volume), 2)
            operator_id = entities.get(aggregate.siren)
            macs.append(
                MacFossilFuel(
                    operator_id=operator_id,
                    unknown_siren=aggregate.siren if operator_id is None else "",
                    fuel=fuels[aggregate.fuel_label],
                    volume=volume,
                    unit=aggregate.unit,
                    period=aggregate.period,
                    year=aggregate.end_date.year,
                    start_date=aggregate.start_date,
                    end_date=aggregate.end_date,
                )
            )
        return macs
