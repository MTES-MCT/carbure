import { useTranslation } from "react-i18next"

import { SiteTypeEnum } from "api-schema"
import { Text } from "common/components/text"
import { Unit } from "common/types"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { formatUnitActionDecimal } from "traceability/utils/formatters"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import {
  ActionSiteFieldOptions,
  useActionFields,
} from "traceability/hooks/action-fields"
import { useDeleteActionCommand } from "traceability/hooks/use-delete-action-command"
import { ActionIndustry, ActionQuery, ActionType } from "traceability/types"
import { ActionsPageProps } from "traceability/components/actions-page"

const H2_LOT_QUERY: Partial<ActionQuery> = {
  type: [ActionType.CONSUME],
}

const H2_SITE_FIELD_OPTIONS: ActionSiteFieldOptions = {
  siteTypes: [SiteTypeEnum.H2_REFUELING_STATION],
}

export function useH2LotsPage(): ActionsPageProps {
  const { t } = useTranslation()
  const { canAccessAdmin } = useH2Permissions()

  const filters = useActionFilters({
    origin_material: { label: t("Nature d'H2") },
    recipient: { hidden: !canAccessAdmin },
    sender: { hidden: !canAccessAdmin },
  })

  const columns = useActionColumns({
    holder: { hidden: !canAccessAdmin },
    site: { header: t("Station") },
    origin_material: { header: t("Nature d'H2") },
  })

  const fields = useActionFields({
    origin_material: { label: t("Nature d'hydrogène") },
    site: { label: t("Station"), options: H2_SITE_FIELD_OPTIONS },
    quantity: { label: t("Quantité consommée") },
    working_date: { label: t("Date de consommation") },
  })

  const deleteCommand = useDeleteActionCommand()

  return {
    industry: ActionIndustry.H2,
    fixedQuery: H2_LOT_QUERY,

    listTitle: t("Lots d'hydrogène"),
    detailTitle: t("Lot d'hydrogène n˚"),
    emptyLabel: t("Aucun lot"),

    filters: [
      filters.year,
      filters.status,
      filters.sender,
      filters.recipient,
      filters.origin_material,
      filters.period,
      filters.site,
      filters.shipping_method,
    ],

    columns: [
      columns.status,
      columns.holder,
      columns.period,
      columns.pos_id,
      columns.site,
      columns.origin_material,
      columns.quantity,
      columns.total_emissions,
    ],

    fieldsets: [
      {
        legend: t("Production"),
        fields: [fields.certificate, fields.origin_material, fields.pos_id],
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
        fields: [fields.site, fields.quantity, fields.working_date],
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

    commands: [deleteCommand],

    renderQuantityTotal: (count, total) =>
      t("{{count}} lots pour un total de {{total}}", {
        count,
        total: formatUnitActionDecimal(total ?? 0, Unit.kg),
      }),
  }
}
