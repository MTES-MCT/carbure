import { useTranslation } from "react-i18next"
import { Cell } from "common/components/table2"
import { Unit } from "common/types"
import { ActionsPageProps } from "traceability/components/actions-page"
import { DeleteActionButton } from "traceability/components/delete-action-button"
import type { ShippingDistanceOptions } from "traceability/components/action-fields"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFields } from "traceability/hooks/action-fields"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionIndustry, ActionQuery, ActionType } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"
import { GhgReductionCell } from "solid-biomass/components/ghg-reduction-cell"

const SOLID_BIOMASS_LOT_QUERY: Partial<ActionQuery> = {
  type: [ActionType.CONSUME],
}

const SOLID_BIOMASS_DISTANCE_OPTIONS: ShippingDistanceOptions = {
  ranges: [
    { min: 1, max: 500 },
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
    fixedQuery: SOLID_BIOMASS_LOT_QUERY,

    listTitle: t("Lots"),
    detailTitle: t("Lot de biomasse solide n˚"),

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
      { ...columns.material, header: t("Combustible") },
      { ...columns.working_year, header: t("Année de livraison") },
      columns.shipping_distance_range,
      columns.quantity,
      {
        key: "ghg_reduction_sort_key",
        header: t("Réduction GES"),
        cell: (action) => <GhgReductionCell action={action} />,
      },
    ],

    fieldsets: [
      {
        legend: t("Produit"),
        fields: [
          { ...fields.material, label: t("Combustible") },
          fields.material_category,
          fields.quantity,
        ],
      },
      {
        legend: t("Livraison"),
        fields: [
          { ...fields.working_year, label: t("Année de livraison") },
          fields.supply_country,
          {
            ...fields.shipping_distance_range,
            options: SOLID_BIOMASS_DISTANCE_OPTIONS,
          },
          fields.site,
        ],
      },
    ],

    emissionFields: ["eec", "el", "ep", "etd", "eu", "esca", "eccs", "eccr"],

    renderQuantityTotal: (count, total) =>
      t("{{count}} lots pour un total de {{total}}", {
        count,
        total: formatUnitActionDecimal(total ?? 0, Unit.kg),
      }),

    renderDetailActions: (action) => <DeleteActionButton action={action} />,
  }
}
