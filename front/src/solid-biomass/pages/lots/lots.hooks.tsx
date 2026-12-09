import { useTranslation } from "react-i18next"
import { SiteTypeEnum } from "api-schema"
import { Cell } from "common/components/table2"
import { Unit } from "common/types"
import { formatDate } from "common/utils/formatters"
import { ActionsPageProps } from "traceability/components/actions-page"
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
    },
    filters: [
      filters.year,
      filters.category,
      { ...filters.material, label: t("Combustible") },
    ],
    columns: [
      { header: t("Durabilité"), cell: () => <Cell text="-" /> },
      { ...columns.pos_id, header: t("N° de lot") },

      { ...columns.material, header: t("Combustible") },
      columns.quantity,
      {
        key: "shipping_distance",
        header: t("Distance"),
        cell: (action) => (
          <Cell
            text={action.shipping_distance?.toString() ?? "-"}
            sub={action.shipping_distance != null ? "km" : undefined}
          />
        ),
      },
      {
        key: "working_date",
        header: t("Date de consommation"),
        cell: (action) => <Cell text={formatDate(action.working_date)} />,
      },
    ],
    fieldsets: [
      {
        legend: t("Production"),
        fields: [
          fields.certificate,
          { ...fields.material, label: t("Combustible") },
          { ...fields.pos_id, label: t("N° de lot") },
        ],
      },
      {
        legend: t("Transport"),
        fields: [
          fields.shipping_method,
          fields.shipping_distance,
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
