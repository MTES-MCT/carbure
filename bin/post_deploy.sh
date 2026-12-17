#! /usr/bin/env bash

set -euo pipefail

# Set the database default before migrations create new tables.
python3 ./web/manage.py ensure_database_collation

# apply new migrations
python3 ./web/manage.py migrate --noinput

# fill database with static fixtures
python3 ./web/fixtures/load_biocarburants.py
python3 ./web/fixtures/load_countries.py
python3 ./web/fixtures/load_matierespremieres.py
python3 ./web/traceability/fixtures/load_materials.py
python3 ./web/fixtures/load_airports.py
python3 ./web/fixtures/load_fossil_fuel_categories.py
python3 ./web/fixtures/load_fossil_fuels.py
python3 ./web/fixtures/load_fossil_fuel_consideration_rates.py
python3 ./web/fixtures/load_regions.py
python3 ./web/fixtures/load_departments.py
python3 ./web/fixtures/load_doublecounted_units.py
python3 ./web/fixtures/biomethane/load_biomethane_DREAL.py
python3 ./web/fixtures/biomethane/load_biomethane_ADEME.py
python3 ./web/fixtures/biomethane/load_biomethane_providers.py
python3 ./web/fixtures/load_DGDDI.py
# UDB data seed
python3 ./web/fixtures/load_udb_data.py
