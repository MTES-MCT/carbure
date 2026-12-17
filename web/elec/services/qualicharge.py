from django.db import models
from django.db.models import Q
from rest_framework import serializers

from adapters.logger import log_exception
from core.models import Entity
from elec.models import ElecProvisionCertificate, ElecProvisionCertificateQualicharge
from elec.repositories.meter_reading_repository import MeterReadingRepository

CERTIFICATE_PROCESSING_ERROR = "CERTIFICATE_PROCESSING_ERROR"
CERTIFICATE_PROCESSING_ERROR_MESSAGE = "Unable to process this certificate."


def _is_list_item_errors(errors):
    return isinstance(errors, dict) and all(isinstance(index, int) for index in errors)


def handle_bulk_create_validation_errors(request, serializer):
    if any(not isinstance(index, int) for index in serializer.errors):
        raise serializers.ValidationError(serializer.errors)

    errors = []
    for idx, item_errors in serializer.errors.items():
        item_data = request.data[idx]
        if not item_errors:
            continue

        entity = item_data.get("entity", "")
        siren = item_data.get("siren", "")

        # Errors at entity level
        for field, messages in item_errors.items():
            if field != "operational_units" or not _is_list_item_errors(messages):
                errors.append({"index": idx, "entity": entity, "siren": siren, "field": field, "errors": messages})

        # Errors at operational unit level
        if _is_list_item_errors(item_errors.get("operational_units")):
            operational_units = item_data.get("operational_units", [])
            for unit_idx, unit_error in item_errors["operational_units"].items():
                unit_data = operational_units[unit_idx]
                if not unit_error:
                    continue

                code = unit_data.get("code", "")

                for field, messages in unit_error.items():
                    if field != "stations" or not _is_list_item_errors(messages):
                        errors.append(
                            {"index": idx, "entity": entity, "unit_code": code, "field": field, "errors": messages}
                        )

                # Errors at station level
                if _is_list_item_errors(unit_error.get("stations")):
                    stations = unit_data.get("stations", [])
                    for station_idx, station_error in unit_error["stations"].items():
                        station_data = stations[station_idx]
                        if not station_error:
                            continue

                        station_id = station_data.get("id", "")

                        for field, messages in station_error.items():
                            errors.append(
                                {
                                    "index": idx,
                                    "entity": entity,
                                    "unit_code": code,
                                    "station_id": station_id,
                                    "field": field,
                                    "errors": messages,
                                }
                            )

    raise serializers.ValidationError({"status": "validation_error", "errors": errors})


def resolve_cpo(siren):
    """
    Resolve CPO entity from SIREN, handling duplicates by selecting the master entity.

    Returns:
        tuple: (cpo_entity, unknown_siren)
            - If entity found: (Entity, None)
            - If not found: (None, siren)
            - If multiple found and master exists: (master_Entity, None)
            - If multiple found but no master: (None, siren)
    """
    try:
        return Entity.objects.get(registration_id=siren, entity_type=Entity.CPO, is_enabled=True), None
    except Entity.DoesNotExist:
        return None, siren
    except Entity.MultipleObjectsReturned:
        try:
            return Entity.objects.get(registration_id=siren, entity_type=Entity.CPO, is_master=True, is_enabled=True), None
        except Entity.DoesNotExist:
            return None, siren


def process_certificates_batch(validated_data):
    """
    Process a batch of certificates and create/update Qualicharge provision certificates.
    Must be called inside a transaction so row locks remain held until the import completes.

    Args:
        validated_data: List of validated items from serializer

    Returns:
        tuple: (errors, stats)
            - errors: List of error dictionaries for certificates that failed to process
            - stats: Dict keyed by SIREN with {"created": n, "updated": n} counts
    """
    errors = []
    stats = {}
    certificates_to_create = []
    certificates_to_update = []

    # Collect all station_ids to fetch existing certificates in one query
    all_station_keys = []
    for item in validated_data:
        for unit in item["operational_units"]:
            for station in unit.get("stations", []):
                station_id = station["id"]
                date_from = unit["from"]
                date_to = unit["to"]
                all_station_keys.append((station_id, date_from, date_to))

    # Fetch existing certificates in one query
    existing_certs = {}
    double_validated = set()
    if all_station_keys:
        query = Q()
        for station_id, date_from, date_to in all_station_keys:
            query |= Q(station_id=station_id, date_from=date_from, date_to=date_to)

        for cert in ElecProvisionCertificateQualicharge.objects.filter(query).order_by("id").select_for_update():
            key = (cert.station_id, cert.date_from, cert.date_to)
            existing_certs[key] = cert
            if cert.validated_by == ElecProvisionCertificateQualicharge.BOTH:
                double_validated.add(key)

    # Prepare bulk operations
    for item in validated_data:
        siren = item["siren"]
        cpo, unknown_siren = resolve_cpo(siren)
        stats.setdefault(siren, {"created": 0, "updated": 0})

        for unit in item["operational_units"]:
            before_create = len(certificates_to_create)
            before_update = len(certificates_to_update)

            unit_errors = _prepare_certificates_bulk(
                unit, cpo, unknown_siren, double_validated, existing_certs, certificates_to_create, certificates_to_update
            )
            errors.extend(unit_errors)

            stats[siren]["created"] += len(certificates_to_create) - before_create
            stats[siren]["updated"] += len(certificates_to_update) - before_update

    # Execute bulk operations
    if certificates_to_create:
        ElecProvisionCertificateQualicharge.objects.bulk_create(certificates_to_create, batch_size=100)

    if certificates_to_update:
        ElecProvisionCertificateQualicharge.objects.bulk_update(
            certificates_to_update,
            ["cpo", "unknown_siren", "year", "operating_unit", "energy_amount", "is_controlled_by_qualicharge"],
            batch_size=100,
        )

    return errors, stats


def _prepare_certificates_bulk(unit, cpo, unknown_siren, double_validated, existing_certs, to_create, to_update):
    """
    Prepare certificates for bulk create/update operations.

    Args:
        unit: Operational unit data
        cpo: Resolved CPO entity (can be None)
        unknown_siren: SIREN that couldn't be resolved (can be None)
        double_validated: Set of already double-validated certificates
        existing_certs: Dict of existing certificates by (station_id, date_from, date_to)
        to_create: List to append new certificates
        to_update: List to append certificates to update

    Returns:
        list: List of error dictionaries for stations that failed to process
    """
    errors = []
    code = unit["code"]
    date_from = unit["from"]
    date_to = unit["to"]
    year = date_from.year
    enr_ratio = MeterReadingRepository.get_renewable_share(year)

    for station in unit.get("stations", []):
        station_id = station["id"]

        # Check if already double-validated
        if (station_id, date_from, date_to) in double_validated:
            errors.append({"station_id": station_id, "error": "Provision certificate already validated and created"})
            continue

        try:
            key = (station_id, date_from, date_to)

            if key in existing_certs:
                # Update existing certificate
                cert = existing_certs[key]
                cert.cpo = cpo
                cert.unknown_siren = unknown_siren
                cert.year = year
                cert.operating_unit = code
                cert.energy_amount = station["energy"]
                cert.is_controlled_by_qualicharge = station["is_controlled"]
                to_update.append(cert)
            else:
                # Create new certificate
                to_create.append(
                    ElecProvisionCertificateQualicharge(
                        station_id=station_id,
                        date_from=date_from,
                        date_to=date_to,
                        cpo=cpo,
                        unknown_siren=unknown_siren,
                        year=year,
                        operating_unit=code,
                        energy_amount=station["energy"],
                        is_controlled_by_qualicharge=station["is_controlled"],
                        enr_ratio=enr_ratio,
                    )
                )
        except Exception as e:
            log_exception(e)
            errors.append(
                {
                    "station_id": station_id,
                    "error": CERTIFICATE_PROCESSING_ERROR,
                    "message": CERTIFICATE_PROCESSING_ERROR_MESSAGE,
                }
            )

    return errors


def create_provision_certificates_from_qualicharge(qualicharge_certificates):
    """
    Create provision certificates from Qualicharge data if validated_by is BOTH.
    Groups certificates by CPO, operating unit, date range, year, and renewable ratio.
    """
    BOTH = ElecProvisionCertificateQualicharge.BOTH

    grouped_certificates = (
        qualicharge_certificates.values("cpo", "operating_unit", "date_from", "date_to", "year", "enr_ratio")
        .filter(validated_by=BOTH)
        .annotate(total_renewable_energy=models.Sum(models.F("energy_amount") * models.F("enr_ratio")))
        .order_by("cpo", "operating_unit", "date_from", "date_to")
    )

    provision_certificates_to_create = [
        ElecProvisionCertificate(
            cpo_id=certificate["cpo"],
            operating_unit=certificate["operating_unit"],
            energy_amount=certificate["total_renewable_energy"],
            enr_ratio=certificate["enr_ratio"],
            quarter=(certificate["date_from"].month - 1) // 3 + 1,
            year=certificate["year"],
            date_from=certificate["date_from"],
            date_to=certificate["date_to"],
            compensation=False,
            source=ElecProvisionCertificate.QUALICHARGE,
        )
        for certificate in grouped_certificates
    ]

    ElecProvisionCertificate.objects.bulk_create(provision_certificates_to_create)
