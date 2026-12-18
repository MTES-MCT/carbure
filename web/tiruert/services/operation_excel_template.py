import os
import tempfile
from io import BufferedReader

import xlsxwriter
from django.db.models import Q

from core.models import Biocarburant, CarbureLot, Entity
from tiruert.models import Operation
from tiruert.services.balance import BalanceService
from tiruert.services.debt import DebtService
from tiruert.services.energy import GHG_REFERENCE_RED_II


def get_tiruert_operator_queryset():
    """Get queryset of entities authorized as operation recipients in TIRUERT."""
    return (
        Entity.objects.filter(
            is_enabled=True,
            entity_type=Entity.OPERATOR,
            is_tiruert_liable=True,
        )
        .exclude(accise_number__exact="")
        .order_by("name")
    )


TABLE_HEADERS = [
    ("ID Carbure", "carbure_id"),
    ("Lot id", "lot_id"),
    ("Taux d'émission (gCO₂/MJ)", "emission_rate_per_mj"),
    ("Biocarburant", "biofuel"),
    ("Catégorie", "customs_category"),
    ("Matière première", "feedstock"),
    ("Volume disponible (L)", "available_volume"),
    ("Volume à prélever (L)", "volume"),
    ("Type d'opération", "operation_type"),
    ("Destinataire", "credited_entity_name"),
    ("Destinataire id", "credited_entity"),
    ("Émissions évitées estimées (tCO₂)", "avoided_emissions_tco2"),
    ("PCI du lot (MJ/L)", "lot_pci_litre"),
]

EXCEL_DEBT_REPAYMENT_VOLUME = "ACQUITTEMENT DETTE VOLUME"
EXCEL_DEBT_REPAYMENT_TCO2 = "ACQUITTEMENT DETTE TCO2"

MAIN_SHEET_NAME = "Import d'opérations"
ENTITIES_SHEET_NAME = "Entités"
BIOFUELS_SHEET_NAME = "Biocarburants"
DEBTS_SHEET_NAME = "Dettes"
HEADER_ROW = 0
KEY_ROW = 1
FIRST_DATA_ROW = 2
LAST_DATA_ROW = 10001


def _excel_column_letter(col_index: int) -> str:
    """Return Excel column letter(s) for 0-based index (0=A, 25=Z, 26=AA, ...)."""
    if col_index < 26:
        return chr(65 + col_index)
    return _excel_column_letter(col_index // 26 - 1) + chr(65 + col_index % 26)


COLUMN_BY_KEY = {key: _excel_column_letter(i) for i, (_, key) in enumerate(TABLE_HEADERS)}


def _get_operator_lots(entity_id: int) -> list[dict]:
    """Return lots attached to an operator with their available volume and metadata."""
    operations = Operation.objects.filter(Q(credited_entity_id=entity_id) | Q(debited_entity_id=entity_id))
    lot_balances = BalanceService.calculate_balance(
        operations=operations,
        entity_id=entity_id,
        group_by=BalanceService.GROUP_BY_LOT,
        unit="l",
    )

    lot_ids = [key[-1] for key in lot_balances.keys()]
    lot_metadata = {
        lot_id: (carbure_id or "", feedstock or "", pci_litre)
        for lot_id, carbure_id, feedstock, pci_litre in CarbureLot.objects.filter(id__in=lot_ids).values_list(
            "id", "carbure_id", "feedstock__name", "biofuel__pci_litre"
        )
    }

    lots = []
    for key, entry in lot_balances.items():
        # For GROUP_BY_LOT, key is (sector, customs_category, biofuel_code, lot_id)
        lot_id = key[-1]
        available_volume = round(float(entry.get("available_balance", 0) or 0), 2)
        if available_volume <= 0:
            continue

        carbure_id, feedstock, pci_litre = lot_metadata.get(lot_id, ("", "", None))

        lots.append(
            {
                "lot_id": lot_id,
                "carbure_id": carbure_id,
                "available_volume": available_volume,
                "emission_rate_per_mj": float(entry.get("emission_rate_per_mj", 0) or 0),
                "biofuel": key[2],
                "customs_category": key[1],
                "feedstock": feedstock,
                "lot_pci_litre": pci_litre,
            }
        )

    lots.sort(key=lambda lot: lot["carbure_id"] or "")
    return lots


def create_operation_import_template(entity_id: int) -> BufferedReader:
    temporary_file = tempfile.NamedTemporaryFile(prefix="tiruert_operations_import_template_", suffix=".xlsx", delete=False)
    location = temporary_file.name
    temporary_file.close()

    try:
        workbook = xlsxwriter.Workbook(location)
        try:
            header_format = workbook.add_format({"bold": True, "text_wrap": True, "valign": "vcenter"})
            editable_format = workbook.add_format({"locked": False, "bg_color": "#FFF2CC"})
            decimal_format = workbook.add_format({"num_format": "0.00"})
            editable_decimal_format = workbook.add_format(
                {"locked": False, "num_format": "0.00###############", "bg_color": "#FFF2CC"}
            )

            entities = list(get_tiruert_operator_queryset())
            lots = _get_operator_lots(entity_id)

            _create_main_sheet(
                workbook,
                header_format,
                editable_format,
                editable_decimal_format,
                decimal_format,
                entities,
                lots,
            )
            _create_entities_sheet(workbook, entities)
            _create_biofuels_sheet(workbook)
            _create_debts_sheet(workbook, entity_id)
        finally:
            workbook.close()

        return open(location, "rb")
    except Exception:
        try:
            os.unlink(location)
        except OSError:
            pass
        raise


def _create_main_sheet(
    workbook,
    header_format,
    editable_format,
    editable_decimal_format,
    decimal_format,
    entities,
    lots,
):
    sheet = workbook.add_worksheet(MAIN_SHEET_NAME)
    emissions_format = workbook.add_format({"num_format": "0.000"})

    for col, (label, key) in enumerate(TABLE_HEADERS):
        sheet.write(HEADER_ROW, col, label, header_format)
        sheet.write(KEY_ROW, col, key)

    sheet.set_row(KEY_ROW, None, None, {"hidden": True})
    sheet.set_column(0, 0, 25)
    sheet.set_column(1, 1, None, None, {"hidden": True})
    sheet.set_column(2, 2, 16, decimal_format)
    sheet.set_column(3, 4, 16)
    sheet.set_column(5, 5, 25)
    sheet.set_column(6, 6, 18, decimal_format)
    sheet.set_column(7, 7, 18, editable_decimal_format)
    sheet.set_column(8, 8, 20, editable_format)
    sheet.set_column(9, 9, 30, editable_format)
    credited_entity_col = next(i for i, (_, key) in enumerate(TABLE_HEADERS) if key == "credited_entity")
    emissions_col = next(i for i, (_, key) in enumerate(TABLE_HEADERS) if key == "avoided_emissions_tco2")
    pci_col = next(i for i, (_, key) in enumerate(TABLE_HEADERS) if key == "lot_pci_litre")
    sheet.set_column(credited_entity_col, credited_entity_col, None, None, {"hidden": True})
    sheet.set_column(emissions_col, emissions_col, 25, emissions_format)
    sheet.set_column(pci_col, pci_col, None, None, {"hidden": True})

    for index, lot in enumerate(lots):
        row = FIRST_DATA_ROW + index
        sheet.write_string(row, 0, lot["carbure_id"])
        sheet.write_number(row, 1, lot["lot_id"])
        sheet.write_number(row, 2, lot["emission_rate_per_mj"])
        sheet.write_string(row, 3, lot["biofuel"])
        sheet.write_string(row, 4, lot["customs_category"])
        sheet.write_string(row, 5, lot["feedstock"])
        sheet.write_number(row, 6, lot["available_volume"], decimal_format)
        sheet.write_blank(row, 7, None, editable_decimal_format)
        if lot["lot_pci_litre"] is not None:
            sheet.write_number(row, pci_col, lot["lot_pci_litre"])
        excel_row = row + 1
        volume = f"{COLUMN_BY_KEY['volume']}{excel_row}"
        biofuel = f"{COLUMN_BY_KEY['biofuel']}{excel_row}"
        emission_rate = f"{COLUMN_BY_KEY['emission_rate_per_mj']}{excel_row}"
        match = f"MATCH({biofuel},{BIOFUELS_SHEET_NAME}!$A:$A,0)"
        pci = f"{COLUMN_BY_KEY['lot_pci_litre']}{excel_row}"
        share = f"INDEX({BIOFUELS_SHEET_NAME}!$C:$C,{match})"
        formula = (
            f'=IF({volume}="","",IFERROR(IF(OR(ISBLANK({pci}),ISBLANK({share})),"Indisponible",'
            f'ROUND({volume}*{pci}*{share}*({GHG_REFERENCE_RED_II}-{emission_rate})/1000000,3)),"Indisponible"))'
        )
        sheet.write_formula(row, emissions_col, formula, emissions_format, "")

    sheet.protect(
        "",
        {
            "format_rows": False,
            "format_columns": False,
            "insert_rows": False,
            "delete_rows": False,
            "insert_columns": False,
            "delete_columns": False,
        },
    )

    _add_validations(sheet, entities)
    volume_col = COLUMN_BY_KEY["volume"]
    first_volume = f"{volume_col}{FIRST_DATA_ROW + 1}"
    sheet.conditional_format(
        f"{first_volume}:{volume_col}{LAST_DATA_ROW + 1}",
        {
            "type": "formula",
            "criteria": f'=AND({first_volume}<>"",IFERROR(OR(NOT(ISNUMBER({first_volume})),'
            f"{first_volume}<=0,{first_volume}<>ROUND({first_volume},2)),TRUE))",
            "format": workbook.add_format(
                {
                    "bg_color": "#FFC7CE",
                    "font_color": "#9C0006",
                    "num_format": "[>=0.000000000000001]0.00###############;"
                    "[<=-0.000000000000001]-0.00###############;0.##############E+00",
                }
            ),
        },
    )


def _add_validations(sheet, entities):
    start_row = FIRST_DATA_ROW + 1
    end_row = LAST_DATA_ROW + 1

    lot_id_col = COLUMN_BY_KEY["lot_id"]
    volume_col = COLUMN_BY_KEY["volume"]
    operation_type_col = COLUMN_BY_KEY["operation_type"]
    credited_entity_name_col = COLUMN_BY_KEY["credited_entity_name"]

    sheet.data_validation(
        f"{lot_id_col}{start_row}:{lot_id_col}{end_row}",
        {
            "validate": "integer",
            "criteria": ">=",
            "value": 1,
            "ignore_blank": True,
            "error_title": "Valeur invalide",
            "error_message": "Lot id doit etre un entier positif.",
        },
    )

    sheet.data_validation(
        f"{volume_col}{start_row}:{volume_col}{end_row}",
        {
            "validate": "custom",
            "value": f"=AND(ISNUMBER({volume_col}{start_row}),{volume_col}{start_row}>0,"
            f"ROUND({volume_col}{start_row},2)={volume_col}{start_row})",
            "ignore_blank": True,
            "input_message": "Le volume doit être positif avec au maximum deux décimales. Rouge : valeur invalide.",
            "error_title": "Valeur invalide",
            "error_message": "Le volume doit être positif et comporter au maximum deux décimales.",
        },
    )

    sheet.data_validation(
        f"{operation_type_col}{start_row}:{operation_type_col}{end_row}",
        {
            "validate": "list",
            "source": ["TRANSFERT", "TENEUR", EXCEL_DEBT_REPAYMENT_VOLUME, EXCEL_DEBT_REPAYMENT_TCO2],
            "error_title": "Valeur invalide",
            "error_message": "Choisir un type d'opération dans la liste.",
        },
    )

    if entities:
        entities_count = len(entities)
        source = f"={ENTITIES_SHEET_NAME}!$A$2:$A${entities_count + 1}"
        sheet.data_validation(
            f"{credited_entity_name_col}{start_row}:{credited_entity_name_col}{end_row}",
            {
                "validate": "list",
                "source": source,
                "ignore_blank": True,
                "input_title": "Destinataire",
                "input_message": "Renseigner uniquement pour TRANSFERT.",
                "error_title": "Valeur invalide",
                "error_message": "Destinataire doit etre un opérateur autorisé.",
            },
        )

        credited_entity_col = next(i for i, (_, key) in enumerate(TABLE_HEADERS) if key == "credited_entity")
        for row in range(FIRST_DATA_ROW, LAST_DATA_ROW + 1):
            excel_row = row + 1
            formula = (
                f'=IF({credited_entity_name_col}{excel_row}="","",'
                f"IFERROR(INDEX({ENTITIES_SHEET_NAME}!$B$2:$B${entities_count + 1},"
                f'MATCH({credited_entity_name_col}{excel_row},{ENTITIES_SHEET_NAME}!$A$2:$A${entities_count + 1},0)),""))'
            )
            sheet.write_formula(row, credited_entity_col, formula)


def _create_entities_sheet(workbook, entities):
    sheet = workbook.add_worksheet(ENTITIES_SHEET_NAME)

    sheet.write(0, 0, "Destinataire")
    sheet.write(0, 1, "Id")

    for row, entity in enumerate(entities, start=1):
        sheet.write(row, 0, entity.name)
        sheet.write(row, 1, entity.id)

    sheet.set_column(0, 0, 25)
    sheet.set_column(1, 1, None, None, {"hidden": True})

    sheet.protect()


def _create_debts_sheet(workbook, entity_id):
    sheet = workbook.add_worksheet(DEBTS_SHEET_NAME)

    sheet.write(0, 0, "Biocarburant")
    sheet.write(0, 1, "Catégorie")
    sheet.write(0, 2, "Dette restante (L)")
    sheet.write(0, 3, "Dette restante (tCO₂)")

    for row, debt in enumerate(DebtService.summarize_open_debts(entity_id), start=1):
        sheet.write(row, 0, debt["biofuel"].code or "")
        sheet.write(row, 1, debt["customs_category"])
        sheet.write_number(row, 2, debt["remaining_volume"])
        sheet.write_number(row, 3, debt["remaining_tco2"])

    sheet.set_column(0, 1, 16)
    sheet.set_column(2, 2, 20)
    sheet.set_column(3, 3, 24, workbook.add_format({"num_format": "0.00"}))

    sheet.protect()


def _create_biofuels_sheet(workbook):
    sheet = workbook.add_worksheet(BIOFUELS_SHEET_NAME)

    sheet.write(0, 0, "Biocarburant")
    sheet.write(0, 1, "PCI/L")
    sheet.write(0, 2, "Part renouvelable")

    biofuels = Biocarburant.objects.order_by("name").values_list("code", "pci_litre", "renewable_energy_share")
    for row, (code, pci_litre, renewable_share) in enumerate(biofuels, start=1):
        sheet.write(row, 0, code or "")
        if pci_litre is not None:
            sheet.write_number(row, 1, float(pci_litre))
        if renewable_share is not None:
            sheet.write_number(row, 2, float(renewable_share))

    sheet.set_column(0, 0, 12)

    sheet.protect()
