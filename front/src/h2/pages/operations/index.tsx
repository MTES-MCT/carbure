import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useOperationsActions } from "h2/pages/operations/operations.hooks"
import { BulkStatusButton } from "traceability/components/action-status-button"
import { ActionsPage } from "traceability/components/actions-page"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"

const OperationsPage = () => {
  const { t } = useTranslation()
  const entity = useEntity()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const {
    decisionColumn,
    renderReceivedDetail,
    sentColumn,
    renderSentDetail,
    rejectedColumn,
    renderRejectedDetail,
    confirmRefusals,
    notice,
  } = useOperationsActions()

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
          renderDetailActions: renderReceivedDetail,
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
          renderDetailActions: renderSentDetail,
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
            sentColumn,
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
          renderDetailActions: renderRejectedDetail,
          topActions: entity.canWrite()
            ? (selected) => [
                <BulkStatusButton
                  {...confirmRefusals}
                  selectedIds={selected}
                  industry={pageProps.industry}
                />,
              ]
            : undefined,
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
