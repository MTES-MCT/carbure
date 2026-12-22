import { useTranslation } from "react-i18next"
import { SiteTypeEnum } from "api-schema"
import { Cell } from "common/components/table2"
import { Unit } from "common/types"
import { ActionsPageProps } from "traceability/components/actions-page"
import type { ShippingDistanceOptions } from "traceability/components/action-fields"
import { useActionColumns } from "traceability/hooks/action-columns"
import {
  ActionSiteFieldOptions,
  useActionFields,
} from "traceability/hooks/action-fields"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionIndustry, ActionQuery, ActionType } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

const SOLID_BIOMASS_LOT_QUERY: Partial<ActionQuery> = {
  type: [ActionType.CONSUME],
}

const SOLID_BIOMASS_SITE_FIELD_OPTIONS: ActionSiteFieldOptions = {
  siteTypes: [SiteTypeEnum.ENERGY_INSTALLATION],
}

const SOLID_BIOMASS_DISTANCE_OPTIONS: ShippingDistanceOptions = {
  ranges: [
    { min: 0, max: 500 },
    { min: 500, max: 2500 },
    { min: 2500, max: 10000 },
    { min: 10000, max: null },
  ],
}

export function useSolidBiomassLotsPage(): ActionsPageProps {
  const { t } = useTranslation()
  const columns = useActionColumns()
  const filters = useActionFilters()
  const fields = useActionFields()

  return {
    industry: ActionIndustry.SB,
    listTitle: t("Lots"),
    detailTitle: t("Lot de biomasse solide n˚"),
    fixedQuery: SOLID_BIOMASS_LOT_QUERY,
    tabs: [{ key: "available", label: t("Disponibles") }],
    excelImport: {
      buttonLabel: t("Importer des lots"),
      description: t(
        "Pour importer plusieurs lots à la fois, ajoutez votre fichier Excel ci-dessous."
      ),
      fieldLabels: {
        material: t("Combustible"),
        quantity: t("Quantité livrée (tonnes)"),
        delivery_year: t("Année de livraison"),
        supply_country: t("Pays d'approvisionnement"),
        shipping_distance_max: t("Distance parcourue (km)"),
        use_default_emissions: t("Utiliser les valeurs d'émission de GES"),
        eec: "EEC",
        el: "EL",
        ep: "EP",
        etd: "ETD",
        eu: "EU",
        esca: "ESCA",
        eccs: "ECCS",
        eccr: "ECCR",
      },
    },
    filters: [
      filters.year,
      filters.category,
      { ...filters.material, label: t("Combustible") },
    ],
    columns: [
      { header: t("Durabilité"), cell: () => <Cell text="-" /> },
      { ...columns.carbure_id, header: t("N° de lot") },

      { ...columns.material, header: t("Combustible") },
      columns.quantity,
      columns.shipping_distance_range,
      { ...columns.working_year, header: t("Année de livraison") },
    ],
    fieldsets: [
      {
        legend: t("Production"),
        fields: [
          { ...fields.carbure_id, label: t("N° de lot") },
          fields.certificate,
          { ...fields.material, label: t("Combustible") },
        ],
      },
      {
        legend: t("Transport"),
        fields: [
          fields.shipping_method,
          {
            ...fields.shipping_distance_range,
            options: SOLID_BIOMASS_DISTANCE_OPTIONS,
          },
          fields.shipping_date,
        ],
      },
      {
        legend: t("Consommation"),
        fields: [
          {
            ...fields.site,
            label: t("Installation"),
            options: SOLID_BIOMASS_SITE_FIELD_OPTIONS,
          },
          { ...fields.quantity, label: t("Quantité consommée") },
          { ...fields.working_date, label: t("Date de consommation") },
        ],
      },
      {
        legend: t("Émissions/réductions"),
        fields: [
          fields.ei,
          fields.ep,
          fields.etd,
          fields.eu,
          fields.eccs,
          fields.total_emissions,
        ],
      },
    ],
    renderQuantityTotal: (count, total) =>
      t("{{count}} lots pour un total de {{total}}", {
        count,
        total: formatUnitActionDecimal(total ?? 0, Unit.kg),
      }),
  }
}
