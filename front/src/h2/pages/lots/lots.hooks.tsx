import { useTranslation } from "react-i18next"

import { SiteTypeEnum } from "api-schema"
import { Text } from "common/components/text"
import { Unit } from "common/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import {
  ActionSiteFieldOptions,
  useActionFields,
} from "traceability/hooks/action-fields"
import { DeleteActionButton } from "traceability/components/delete-action-button"
import {
  ActionIndustry,
  ActionOrderBy,
  ActionQuery,
  ActionType,
} from "traceability/types"
import { ActionsPageProps } from "traceability/components/actions-page"

const H2_LOT_QUERY: Partial<ActionQuery> = {
  type: [ActionType.CONSUME],
  // Month of consumption first, then the lot whose status changed last.
  order_by: [
    ActionOrderBy.ValueMinusworking_date,
    ActionOrderBy.ValueMinuslatest_status,
  ],
}

const H2_SITE_FIELD_OPTIONS: ActionSiteFieldOptions = {
  siteTypes: [SiteTypeEnum.H2_REFUELING_STATION],
}

type H2LotsPageConfig = Pick<
  ActionsPageProps,
  | "industry"
  | "listTitle"
  | "detailTitle"
  | "fixedQuery"
  | "filters"
  | "columns"
  | "fieldsets"
  | "renderQuantityTotal"
  | "emptyLabel"
>

export function useH2LotsPage(): {
  page: H2LotsPageConfig
  excelImport: NonNullable<ActionsPageProps["excelImport"]>
  renderDetailActions: NonNullable<ActionsPageProps["renderDetailActions"]>
} {
  const { t } = useTranslation()

  const filters = useActionFilters()
  const columns = useActionColumns()
  const fields = useActionFields()

  const pageColumns = [
    columns.status,
    columns.period,
    columns.pos_id,
    { ...columns.site, header: t("Station") },
    { ...columns.origin_material, header: t("Nature d'H2") },
    columns.quantity,
    columns.total_emissions,
  ]

  return {
    page: {
      industry: ActionIndustry.H2,
      listTitle: t("Lots d'hydrogène"),
      detailTitle: t("Lot d'hydrogène n˚"),
      fixedQuery: H2_LOT_QUERY,
      filters: [
        filters.year,
        filters.status,
        { ...filters.origin_material, label: t("Nature d'H2") },
        filters.period,
        filters.site,
        filters.shipping_method,
      ],
      columns: pageColumns,
      emptyLabel: t("Aucun lot"),
      renderQuantityTotal: (count, total) =>
        t("{{count}} lots pour un total de {{total}}", {
          count,
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        }),
      fieldsets: [
        {
          legend: t("Production"),
          fields: [
            fields.certificate,
            { ...fields.origin_material, label: t("Nature d'hydrogène") },
            fields.pos_id,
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
              label: t("Station"),
              options: H2_SITE_FIELD_OPTIONS,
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
    },
    excelImport: {
      buttonLabel: t("Importer des lots"),
      description: (
        <Text>
          Vous pouvez importer plusieurs lots à la fois en important un fichier
          excel à travers le champ au bas de cette fenêtre.
        </Text>
      ),
      fieldLabels: {
        lot_id: t("ID_LOT/Batch ID"),
        lot_quantity: t("Quantite (kg)"),
        producer: t("Producteur"),
        consumed_on_production_site: t(
          "L'H2 est-il consommé sur le site de production"
        ),
        shipping_fuel_type: t("Type de carburant pour le transport"),
        certificate: t("N° du certificat du producteur"),
        etd1: t("Etd1"),
        etd2: t("Etd2"),
        quantity: t("Quantité consommée (kg)"),
        working_date: t("Mois d'utilisation / consommation"),
      },
    },
    renderDetailActions: (action) => <DeleteActionButton action={action} />,
  }
}
