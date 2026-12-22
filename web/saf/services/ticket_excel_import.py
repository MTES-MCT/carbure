from collections import defaultdict
from decimal import Decimal
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from django.conf import settings
from django.db import transaction
from openpyxl.utils.exceptions import InvalidFileException
from rest_framework.exceptions import ValidationError

from core.excel_importer import ExcelImporter, ExcelValidationError
from core.models import CarbureLot, CarbureNotification, Entity
from saf.models import SafTicketSource, create_ticket_from_source
from saf.models.saf_logistics import SafLogistics
from saf.serializers.saf_excel_import import SafTicketExcelImportResponseSerializer, SafTicketExcelRowSerializer
from saf.services.is_shipping_route_available import is_shipping_route_available
from saf.services.ticket_excel_template import FIRST_DATA_ROW, available_volume, eligible_clients
from transactions.models import Airport

MAX_SOURCE_ID = 2**63 - 1


class SafTicketExcelImportService:
    @staticmethod
    def _parse_rows(file) -> list[tuple[int, dict]]:
        """Read rows with a volume, preserving their original Excel row numbers."""
        try:
            parsed_rows = ExcelImporter.parse(file, header_row=FIRST_DATA_ROW - 1)
        except (BadZipFile, InvalidFileException, ValueError, KeyError, ParseError, EOFError) as exc:
            raise ValidationError({"file": ["Fichier XLSX invalide."]}) from exc

        rows = []
        for row_number, row in enumerate(parsed_rows, FIRST_DATA_ROW + 1):
            if row.get("volume") in (None, ""):
                continue
            rows.append((row_number, row))

        if not rows:
            raise ValidationError({"file": ["Le fichier ne contient aucune ligne avec un volume à affecter."]})
        return rows

    @staticmethod
    def _extract_source_ids(rows) -> set[int]:
        """Collect convertible source IDs for preloading; the serializer validates each row."""
        identifiers = set()
        for _, row in rows:
            value = row.get("ticket_source_id")
            if value in (None, ""):
                continue
            try:
                identifiers.add(int(value))
            except (TypeError, ValueError):
                continue
        return identifiers

    @staticmethod
    def _get_ticket_sources(rows, entity, year, lock):
        """Load the entity's sources for the requested year, locking them when creating tickets."""
        identifiers = SafTicketExcelImportService._extract_source_ids(rows)
        query = (
            SafTicketSource.objects.filter(pk__in=identifiers, added_by=entity, year=year)
            .select_related(
                "biofuel",
                "feedstock",
                "country_of_origin",
                "carbure_producer",
                "carbure_production_site",
                "production_country",
                "origin_lot_site",
            )
            .order_by("id")
        )
        if lock:
            list(query.select_for_update())

        return {source.pk: source for source in query}

    @staticmethod
    def _get_origin_lots(sources, lock):
        """Load origin lots and attach shared instances to their sources, optionally locking them."""
        lot_ids = sorted({source.origin_lot_id for source in sources.values() if source.origin_lot_id})
        query = CarbureLot.objects.filter(pk__in=lot_ids).order_by("id")
        if lock:
            query = query.select_for_update()
        lots = {lot.pk: lot for lot in query}

        for source in sources.values():
            if source.origin_lot_id:
                source.origin_lot = lots[source.origin_lot_id]

        return lots

    @staticmethod
    def _get_route_keys():
        """Load available logistics routes when route checks are enabled."""
        if not settings.ENABLE_SAF_LOGISTICS:
            return set()
        return set(
            SafLogistics.objects.values_list(
                "origin_depot_id", "destination_airport_id", "shipping_method", "has_intermediary_depot"
            )
        )

    @staticmethod
    def _build_lookup_caches(rows, entity, year, lock):
        """Preload sources, lots, eligible clients, airports and logistics routes."""
        sources = SafTicketExcelImportService._get_ticket_sources(rows, entity, year, lock)
        lots = SafTicketExcelImportService._get_origin_lots(sources, lock)
        return {
            "ticket_source_cache": sources,
            "client_cache": {client.pk: client for client in eligible_clients(entity)},
            "airport_cache": {airport.pk: airport for airport in Airport.objects.filter(is_ue_airport=True)},
            "lot_cache": lots,
            "route_keys": SafTicketExcelImportService._get_route_keys(),
        }

    @staticmethod
    def _validate_pos_number(data, pos_numbers_by_lot_id) -> str | None:
        """Check POS consistency and track the chosen number for each origin lot."""
        source = data["ticket_source_id"]
        pos = data["pos_number"]

        if pos and not source.origin_lot_id:
            return "Le numéro POS ne peut pas être enregistré sans lot d'origine."

        if source.origin_lot_id:
            existing_pos = pos_numbers_by_lot_id[source.origin_lot_id]
            if pos and existing_pos and pos != existing_pos:
                return "Numéro POS différent de celui du lot d'origine."
            if pos:
                pos_numbers_by_lot_id[source.origin_lot_id] = pos
        return None

    @staticmethod
    def _validate_accumulated_volume(data, volumes, available) -> str | None:
        """Track assigned volume per source and report amounts exceeding availability."""
        source = data["ticket_source_id"]
        volume = data["volume"]
        if volume <= available:
            volumes[source.pk] += volume
            if volumes[source.pk] <= available:
                return None
        return "Le volume cumulé dépasse le volume disponible."

    @staticmethod
    def _validate_row(data, volumes, pos_numbers_by_lot_id, route_keys) -> dict:
        """Check availability, delivery period, POS, logistics and cumulative volume."""
        source = data["ticket_source_id"]
        available = available_volume(source)
        errors = {}

        if available <= 0:
            errors["ticket_source_id"] = ["Volume disponible insuffisant."]

        if data["assignment_period"] < source.delivery_period:
            errors["assignment_period"] = ["La période précède la date de livraison."]

        pos_error = SafTicketExcelImportService._validate_pos_number(data, pos_numbers_by_lot_id)
        if pos_error:
            errors["pos_number"] = [pos_error]

        if not is_shipping_route_available(
            source.origin_lot_site,
            data["reception_airport"],
            data["shipping_method"],
            data["has_intermediary_depot"],
            route_keys,
        ):
            errors["shipping_method"] = ["Trajet logistique non disponible."]

        volume_error = SafTicketExcelImportService._validate_accumulated_volume(data, volumes, available)
        if volume_error:
            errors["volume"] = [volume_error]
        return errors

    @staticmethod
    def _validate_rows(rows, context):
        """Validate all rows and collect their errors and proposed lot POS numbers."""
        validated_rows = []
        errors = []
        volumes = defaultdict(Decimal)
        pos_numbers_by_lot_id = {lot_id: lot.pos_number for lot_id, lot in context["lot_cache"].items()}

        for row_number, row in rows:
            serializer = SafTicketExcelRowSerializer(data=row, context=context)
            if not serializer.is_valid():
                errors.append({"row": row_number, "errors": serializer.errors})
                continue

            data = serializer.validated_data
            row_errors = SafTicketExcelImportService._validate_row(
                data, volumes, pos_numbers_by_lot_id, context["route_keys"]
            )

            if row_errors:
                errors.append({"row": row_number, "errors": row_errors})
            else:
                validated_rows.append(data)

        if errors:
            raise ExcelValidationError(errors, len(rows))
        return validated_rows, pos_numbers_by_lot_id

    @staticmethod
    def _update_pos_numbers(lots, pos_numbers_by_lot_id):
        """Save proposed POS numbers only on lots without an existing number."""
        for lot_id, pos in pos_numbers_by_lot_id.items():
            lot = lots[lot_id]
            if not lot.pos_number and pos:
                lot.pos_number = pos
                lot.save(update_fields=["pos_number"])

    @staticmethod
    def _create_tickets(rows, entity):
        """Create tickets, update source volumes and notify their recipients."""
        for row in rows:
            source = row["ticket_source_id"]
            client = row["client"]
            volume = row["volume"]
            ticket = create_ticket_from_source(
                source,
                client.pk,
                float(volume),
                None,
                None,
                row["assignment_period"],
                None,
                row["reception_airport"],
                row["consumption_type"],
                row["shipping_method"],
            )
            source.assigned_volume = float(Decimal(str(source.assigned_volume)) + volume)
            source.save(update_fields=["assigned_volume"])
            CarbureNotification.objects.create(
                type=CarbureNotification.SAF_TICKET_RECEIVED,
                dest_id=client.pk,
                send_by_email=False,
                meta={"supplier": entity.name, "ticket_id": ticket.pk, "year": ticket.year},
            )

    @staticmethod
    def _build_response_data(rows, mode) -> dict:
        """Build the ticket preview and include the created count in create mode."""
        tickets = [
            {
                "ticket_source_id": row["ticket_source_id"].pk,
                "client": row["client"].name,
                "volume": float(row["volume"]),
                "assignment_period": row["assignment_period"],
                "reception_airport": row["reception_airport"].name if row["reception_airport"] else None,
            }
            for row in rows
        ]
        if mode == "create":
            return {"tickets": tickets, "created_count": len(tickets)}
        return {"tickets": tickets}

    @staticmethod
    def execute(file, mode: str, entity: Entity, year: int) -> dict:
        """Validate an Excel import and atomically create tickets in create mode."""
        rows = SafTicketExcelImportService._parse_rows(file)

        # Locks precede all row validation so creation uses the same volumes that were checked.
        with transaction.atomic():
            context = SafTicketExcelImportService._build_lookup_caches(rows, entity, year, lock=mode == "create")
            validated_rows, pos_numbers_by_lot_id = SafTicketExcelImportService._validate_rows(rows, context)
            if mode == "create":
                SafTicketExcelImportService._update_pos_numbers(context["lot_cache"], pos_numbers_by_lot_id)
                SafTicketExcelImportService._create_tickets(validated_rows, entity)

        result = SafTicketExcelImportService._build_response_data(validated_rows, mode)
        return SafTicketExcelImportResponseSerializer(result).data
