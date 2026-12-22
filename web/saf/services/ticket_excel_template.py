import tempfile
from decimal import ROUND_HALF_UP, Decimal
from io import BufferedReader
from pathlib import Path

import xlsxwriter
from django.db.models import F, Q

from core.models import Entity
from saf.models import SafTicket, SafTicketSource
from saf.models.saf_logistics import SafLogistics
from transactions.models import Airport

TABLE_HEADERS = [
    ("ID ticket source", "carbure_id"),
    ("N° POS", "pos_number"),
    ("Volume disponible (L)", "available_volume"),
    ("Volume à affecter (L)", "volume"),
    ("Client", "client_name"),
    ("Période d'affectation", "assignment_period"),
    ("Type de consommation", "consumption_type"),
    ("Mode d'expédition", "shipping_method"),
    ("Dépôt intermédiaire", "has_intermediary_depot"),
    ("Aéroport de réception", "reception_airport_name"),
    ("ID source", "ticket_source_id"),
    ("ID client", "client"),
    ("ID aéroport", "reception_airport"),
]
HEADERS = tuple(key for _, key in TABLE_HEADERS)
MAX_ROWS = 10000
FIRST_DATA_ROW = 2


def available_volume(source: SafTicketSource) -> Decimal:
    remaining = Decimal(str(source.total_volume)) - Decimal(str(source.assigned_volume))
    return remaining.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def eligible_clients(entity: Entity):
    if entity.entity_type == Entity.SAF_TRADER:
        return Entity.objects.filter(entity_type=Entity.AIRLINE).order_by("name", "id")
    return Entity.objects.filter(
        Q(entity_type__in=[Entity.AIRLINE, Entity.SAF_TRADER]) | Q(entity_type=Entity.OPERATOR, has_saf=True)
    ).order_by("name", "id")


def create_saf_ticket_import_template(entity: Entity, year: int) -> BufferedReader:
    temporary_file = tempfile.NamedTemporaryFile(prefix="saf_ticket_import_", suffix=".xlsx", delete=False)
    location = temporary_file.name
    temporary_file.close()

    file = None
    try:
        clients = list(eligible_clients(entity))
        airports = list(Airport.objects.filter(is_ue_airport=True).order_by("name", "id"))
        with xlsxwriter.Workbook(location, {"strings_to_formulas": False, "strings_to_urls": False}) as workbook:
            _create_main_sheet(workbook, entity, year, clients, airports)
            _create_logistics_sheet(workbook)
            _create_name_id_sheet(workbook, "Aéroports", "aéroport", airports)
            _create_name_id_sheet(workbook, "Entités", "client", clients)
        file = open(location, "rb")
        return file
    finally:
        if file is None:
            Path(location).unlink(missing_ok=True)


def _create_main_sheet(workbook, entity, year, clients, airports):
    sheet = workbook.add_worksheet("Affectations")
    header_format = workbook.add_format({"bold": True, "text_wrap": True, "valign": "vcenter"})
    for column, (label, key) in enumerate(TABLE_HEADERS):
        sheet.write(0, column, label, header_format)
        sheet.write(1, column, key)
    sheet.set_row(0, 30)
    sheet.set_row(1, None, None, {"hidden": True})
    sheet.freeze_panes(FIRST_DATA_ROW, 0)
    sheet.set_column(0, 9, 24)
    sheet.set_column(10, 12, None, None, {"hidden": True})
    sheet.set_column(1, 1, 24, workbook.add_format({"num_format": "@"}))

    sources = (
        SafTicketSource.objects.filter(added_by=entity, year=year, total_volume__gt=F("assigned_volume"))
        .select_related("origin_lot")
        .order_by("id")
    )
    row = FIRST_DATA_ROW
    for source in sources:
        available = available_volume(source)
        if available <= 0:
            continue
        sheet.write_string(row, 0, source.carbure_id or "")
        sheet.write_string(row, 1, source.origin_lot.pos_number or "" if source.origin_lot else "")
        sheet.write_number(row, 2, float(available))
        sheet.write_number(row, 10, source.pk)
        row += 1
    _add_validations(workbook, sheet, clients, airports)


def _create_reference_sheet(workbook, name):
    sheet = workbook.add_worksheet(name)
    sheet.freeze_panes(1, 0)
    sheet.set_column(0, 5, 28)
    sheet.protect()
    return sheet


def _create_name_id_sheet(workbook, name, label, objects):
    sheet = _create_reference_sheet(workbook, name)
    sheet.set_column(1, 1, None, None, {"hidden": True})
    sheet.write_row(0, 0, [label, "id"])
    for row, obj in enumerate(objects, 1):
        sheet.write_row(row, 0, [obj.name, obj.pk])


def _create_logistics_sheet(workbook):
    sheet = _create_reference_sheet(workbook, "SAF logistics")
    sheet.write_row(0, 0, ["dépôt", "id dépôt", "aéroport", "id aéroport", "mode", "dépôt intermédiaire"])
    routes = SafLogistics.objects.select_related("origin_depot", "destination_airport").order_by("id")
    for row, route in enumerate(routes, 1):
        sheet.write_row(
            row,
            0,
            [
                route.origin_depot.name if route.origin_depot else "",
                route.origin_depot_id,
                route.destination_airport.name if route.destination_airport else "",
                route.destination_airport_id,
                route.shipping_method,
                route.has_intermediary_depot,
            ],
        )


def _add_validations(workbook, sheet, clients, airports):
    for column, reference_sheet, range_name, count in (
        (4, "Entités", "SafImportClients", len(clients)),
        (9, "Aéroports", "SafImportAirports", len(airports)),
    ):
        if count:
            workbook.define_name(range_name, f"='{reference_sheet}'!$A$2:$A${count + 1}")
            sheet.data_validation(
                FIRST_DATA_ROW, column, MAX_ROWS + 1, column, {"validate": "list", "source": f"={range_name}"}
            )
    _add_reference_formulas(sheet, len(clients), len(airports))
    sheet.data_validation(
        FIRST_DATA_ROW,
        5,
        MAX_ROWS + 1,
        5,
        {
            "validate": "any",
            "show_input": True,
            "input_title": "Période d'affectation",
            "input_message": (
                "Format attendu : AAAAMM (année sur 4 chiffres et mois sur 2 chiffres).\n"
                "Exemple : 202612 pour décembre 2026."
            ),
        },
    )
    for column, choices in (
        (6, [choice[0] for choice in SafTicket.CONSUMPTION_TYPES]),
        (7, [choice[0] for choice in SafLogistics.SHIPPING_METHODS]),
        (8, ["OUI", "NON"]),
    ):
        sheet.data_validation(FIRST_DATA_ROW, column, MAX_ROWS + 1, column, {"validate": "list", "source": choices})


def _add_reference_formulas(sheet, client_count, airport_count):
    for column, name_column, reference_sheet, count in (
        (11, "E", "Entités", client_count),
        (12, "J", "Aéroports", airport_count),
    ):
        if not count:
            continue
        names = f"'{reference_sheet}'!$A$2:$A${count + 1}"
        ids = f"'{reference_sheet}'!$B$2:$B${count + 1}"
        for row in range(FIRST_DATA_ROW, MAX_ROWS + FIRST_DATA_ROW):
            name_cell = f"{name_column}{row + 1}"
            formula = (
                f'=IF({name_cell}="","",IF(COUNTIF({names},{name_cell})<>1,"",'
                f'IFERROR(INDEX({ids},MATCH({name_cell},{names},0)),"")))'
            )
            sheet.write_formula(row, column, formula, None, "")
