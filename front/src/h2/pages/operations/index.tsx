import { useTranslation } from "react-i18next"

import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useOperationsActions } from "h2/pages/operations/operations.hooks"
import { ActionsPage } from "traceability/components/actions-page"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"

const OperationsPage = () => {
  const { t } = useTranslation()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const { decisionColumn, rejectedColumn, notice, renderDetailActions } =
    useOperationsActions()

  return (
    <ActionsPage
      {...pageProps}
      renderDetailActions={renderDetailActions}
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
            filters.year,
            filters.sender,
            filters.period,
            filters.origin_material,
          ],
          columns: [
            columns.status,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity,
            columns.sender,
            decisionColumn,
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
            filters.year,
            filters.liableHolder,
            filters.period,
            filters.origin_material,
          ],
          columns: [
            columns.status,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity,
            columns.liableHolder,
          ],
        },
        {
          key: "accepted",
          label: t("Acceptés"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.ACCEPTED],
            side: ActionSide.sender,
          },
          emptyLabel: t("Aucune cession acceptée."),
          filters: [
            filters.year,
            filters.liableHolder,
            filters.period,
            filters.origin_material,
          ],
          columns: [
            columns.status,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity,
            columns.liableHolder,
          ],
        },
        {
          key: "rejected",
          label: t("Refusés"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.REJECTED],
            side: ActionSide.sender,
          },
          notice: notice,
          emptyLabel: t("Aucune cession refusée."),
          filters: [
            filters.year,
            filters.liableHolder,
            filters.period,
            filters.origin_material,
          ],
          columns: [
            columns.status,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity,
            columns.liableHolder,
            rejectedColumn,
          ],
        },
      ]}
    />
  )
}

export default OperationsPage
