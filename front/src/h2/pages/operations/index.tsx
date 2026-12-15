import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useOperationsActions } from "h2/pages/operations/operations.hooks"
import { BulkStatusButton } from "traceability/components/action-status-button"
import { ActionsPage } from "traceability/components/actions-page"
import { useSignedQuantityColumn } from "traceability/components/signed-quantity/signed-quantity"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"

const OperationsPage = () => {
  const { t } = useTranslation()
  const entity = useEntity()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const quantity = useSignedQuantityColumn()
  const {
    renderAllDetail,
    decisionColumn,
    renderReceivedDetail,
    sentColumn,
    renderSentDetail,
    confirmRefusals,
  } = useOperationsActions()
  const { renderQuantityTotal: _total, ...operationsPageProps } = pageProps

  const sharedFilters = [
    filters.year,
    filters.period,
    filters.origin_material,
    filters.status,
  ]
  const sharedColumns = [
    columns.status,
    columns.carbure_id,
    columns.previous_material,
    columns.period,
    columns.total_emissions,
  ]

  return (
    <ActionsPage
      {...operationsPageProps}
      listTitle={t("Opérations")}
      tabs={[
        {
          key: "all",
          label: t("Tous"),
          query: {
            type: [ActionType.VALORIZE, ActionType.TRANSFER],
          },
          renderDetailActions: renderAllDetail,
          emptyLabel: t("Aucune opération."),
          filters: [
            ...sharedFilters,
            ...(!entity.isHRS ? [filters.sender] : []),
            filters.recipient,
          ],
          columns: [
            ...sharedColumns,
            ...(!entity.isHRS ? [columns.sender] : []),
            columns.recipient,
            quantity,
          ],
        },
        {
          key: "sent",
          label: t("Envoyés"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.PENDING, ActionStatus.REJECTED],
            side: ActionSide.sender,
          },
          renderDetailActions: renderSentDetail,
          emptyLabel: t("Aucune cession envoyée."),
          filters: [...sharedFilters, filters.recipient],
          topActions: entity.canWrite()
            ? (selected) => [
                <BulkStatusButton
                  {...confirmRefusals}
                  selectedIds={selected}
                  industry={pageProps.industry}
                />,
              ]
            : undefined,
          columns: [...sharedColumns, columns.recipient, quantity, sentColumn],
        },
        ...(!entity.isHRS
          ? [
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
                filters: [...sharedFilters, filters.sender],
                columns: [
                  ...sharedColumns,
                  columns.sender,
                  quantity,
                  decisionColumn,
                ],
              },
            ]
          : []),
      ]}
    />
  )
}

export default OperationsPage
