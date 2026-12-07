import { useTranslation } from "react-i18next"

import { Unit } from "common/types"
import { ActionsPageProps } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFields } from "traceability/hooks/action-fields"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import {
  ActionIndustry,
  ActionQuery,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

const H2_TRANSFER_QUERY: Partial<ActionQuery> = {
  type: [ActionType.TRANSFER],
}

type H2TransferCertificatesPageConfig = Pick<
  ActionsPageProps,
  | "industry"
  | "listTitle"
  | "detailTitle"
  | "fixedQuery"
  | "tabs"
  | "filters"
  | "columns"
  | "fieldsets"
  | "renderQuantityTotal"
>

export function useH2TransferCertificatesPage(): {
  page: H2TransferCertificatesPageConfig
} {
  const { t } = useTranslation()

  const filters = useActionFilters()
  const columns = useActionColumns()
  const fields = useActionFields()

  const sharedColumns = [
    { ...columns.carbure_id, header: t("N˚ d'identifiant Carbure") },
    columns.previous_material,
    columns.period,
    columns.total_emissions,
    columns.quantity,
    { ...columns.holder, header: t("Redevable") },
  ]

  return {
    page: {
      industry: ActionIndustry.H2,
      listTitle: t("Certificats"),
      detailTitle: t("Certificat d'hydrogène n˚"),
      fixedQuery: H2_TRANSFER_QUERY,
      tabs: [
        {
          key: "pending",
          label: t("En attente"),
          query: { status: [ActionStatus.PENDING] },
          emptyLabel: t("Aucune cession en attente."),
        },
        {
          key: "accepted",
          label: t("Acceptés"),
          query: { status: [ActionStatus.ACCEPTED] },
          emptyLabel: t("Aucune cession acceptée."),
        },
        {
          key: "rejected",
          label: t("Refusés"),
          query: { status: [ActionStatus.REJECTED] },
          emptyLabel: t("Aucune cession refusée."),
        },
      ],
      filters: [
        filters.year,
        { ...filters.holder, label: t("Redevable") },
        filters.period,
        filters.origin_material,
      ],
      columns: sharedColumns,
      renderQuantityTotal: (count, total) =>
        t("{{count}} certificats pour un total de {{total}}", {
          count,
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        }),
      fieldsets: [
        {
          legend: t("Cession"),
          fields: [
            fields.carbure_id,
            { ...fields.holder, label: t("Redevable") },
            { ...fields.quantity, label: t("Quantité cédée") },
            { ...fields.working_date, label: t("Date de création") },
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
  }
}
