import { useTranslation } from "react-i18next"

import { Button } from "common/components/button2"
import { usePortal } from "common/components/portal"
import { Unit } from "common/types"
import { compact } from "common/utils/collection"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateDialog } from "h2/pages/certificates/components/transfer-certificate-dialog"
import { ActionsPageProps } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFields } from "traceability/hooks/action-fields"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import {
  type Action,
  ActionIndustry,
  ActionQuery,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

const H2_VOLUME_QUERY: Partial<ActionQuery> = {
  type: [ActionType.VALORIZE],
}

type H2VolumesPageConfig = Pick<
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

export function useH2VolumesPage(): { page: H2VolumesPageConfig } {
  const { t } = useTranslation()

  const filters = useActionFilters()
  const columns = useActionColumns()
  const fields = useActionFields()
  const { canValidateCertificates } = useH2Permissions()
  const portal = usePortal()

  const sharedColumns = [
    { ...columns.carbure_id, header: t("N˚ d'identifiant Carbure") },
    columns.previous_material,
    columns.period,
    columns.total_emissions,
  ]
  const transfer = canValidateCertificates && {
    header: t("Actions"),
    cell: (action: Action) => (
      <Button
        captive
        title={t("Céder")}
        priority="secondary"
        iconId="ri-send-plane-line"
        size="small"
        onClick={() =>
          portal((close) => (
            <TransferCertificateDialog onClose={close} action={action} />
          ))
        }
      />
    ),
  }

  return {
    page: {
      industry: ActionIndustry.H2,
      listTitle: t("Volumes H2"),
      detailTitle: t("Volume d'hydrogène n˚"),
      fixedQuery: H2_VOLUME_QUERY,
      tabs: [
        {
          key: "available",
          label: t("Disponible"),
          query: {
            status: [ActionStatus.CREATED],
            quantity_available: true,
          },
          emptyLabel: t("Aucun volume disponible."),
          columns: compact([columns.quantity_available, transfer]),
        },
        {
          key: "history",
          label: t("Historique"),
          query: {
            status: [ActionStatus.CREATED],
            quantity_available: false,
          },
          emptyLabel: t("Aucun volume n'a encore été entièrement cédé."),
          columns: [columns.quantity_available],
        },
      ],
      filters: [filters.year, filters.period, filters.origin_material],
      columns: sharedColumns,
      renderQuantityTotal: (count, total) =>
        t("{{count}} volumes pour un total de {{total}}", {
          count,
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        }),
      fieldsets: [
        {
          legend: t("Volume"),
          fields: [
            fields.carbure_id,
            { ...fields.quantity, label: t("Quantité certifiée") },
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
