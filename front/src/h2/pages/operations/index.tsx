import { useTranslation } from "react-i18next"

import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { ActionsPage } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"

const OperationsPage = () => {
  const { t } = useTranslation()
  const actionColumns = useActionColumns()
  const actionFilters = useActionFilters()
  const { columns, filters, pageProps } = useCertificateOverrides()

  return (
    <ActionsPage
      {...pageProps}
      listTitle={t("Opérations H2")}
      tabs={[
        {
          key: "received",
          label: t("Reçus"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.PENDING],
            side: ActionSide.recipient,
          },
          emptyLabel: t("Aucune cession reçue."),
          filters: [
            actionFilters.year,
            actionFilters.sender,
            actionFilters.period,
            filters.nature,
          ],
          columns: [
            actionColumns.status,
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity,
            actionColumns.sender,
          ],
        },
        {
          key: "sent",
          label: t("Envoyés"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.PENDING],
            side: ActionSide.sender,
          },
          emptyLabel: t("Aucune cession envoyée."),
          filters: [
            actionFilters.year,
            filters.liableHolder,
            actionFilters.period,
            filters.nature,
          ],
          columns: [
            actionColumns.status,
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity,
            columns.liableHolder,
          ],
        },
        {
          key: "accepted",
          label: t("Acceptés"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.ACCEPTED],
          },
          emptyLabel: t("Aucune cession acceptée."),
          filters: [
            actionFilters.year,
            filters.liableHolder,
            actionFilters.period,
            filters.nature,
          ],
          columns: [
            actionColumns.status,
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity,
            columns.liableHolder,
          ],
        },
        {
          key: "rejected",
          label: t("Refusés"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.REJECTED],
          },
          emptyLabel: t("Aucune cession refusée."),
          filters: [
            actionFilters.year,
            filters.liableHolder,
            actionFilters.period,
            filters.nature,
          ],
          columns: [
            actionColumns.status,
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity,
            columns.liableHolder,
          ],
        },
      ]}
    />
  )
}

export default OperationsPage
