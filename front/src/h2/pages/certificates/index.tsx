import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { compact } from "common/utils/collection"
import { TransferCertificateButton } from "h2/components/transfer-certificate-dialog"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useCancelTransfer } from "h2/hooks/use-cancel-transfer"
import { useConfirmRefusal } from "h2/hooks/use-confirm-refusal"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { BulkStatusButton } from "traceability/components/action-status-button"
import { ActionsPage } from "traceability/components/actions-page"
import {
  Action,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"

const CertificatesPage = () => {
  const { t } = useTranslation()
  const entity = useEntity()
  const routes = useRoutes()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const { canValidateCertificates } = useH2Permissions()
  const confirmRefusal = useConfirmRefusal()
  const cancelTransfer = useCancelTransfer()
  const transferColumn = {
    ...columns.transfer,
    cell: (action: Action) => (
      <TransferCertificateButton
        action={action}
        lotPath={
          action.parent
            ? routes
                .HYDROGEN(new Date(action.parent.working_date).getFullYear())
                .LOT(action.parent.id)
            : undefined
        }
      />
    ),
  }

  return (
    <ActionsPage
      {...pageProps}
      listTitle={t("Certificats")}
      tabs={[
        {
          key: "available",
          label: t("Disponibles"),
          query: {
            type: [ActionType.VALORIZE],
            status: [ActionStatus.CREATED],
            quantity_available: true,
          },
          emptyLabel: t("Aucun certificat disponible."),
          filters: [filters.year, filters.period, filters.origin_material],
          columns: compact([
            columns.availableStatus,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity_available,
            canValidateCertificates && transferColumn,
          ]),
        },
        {
          key: "pending",
          label: t("En attente"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.PENDING],
          },
          renderDetailActions: cancelTransfer.renderDetailActions,
          emptyLabel: t("Aucune cession en attente."),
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
            cancelTransfer.column,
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
          notice: confirmRefusal.notice,
          renderDetailActions: confirmRefusal.renderDetailActions,
          topActions: entity.canWrite()
            ? (selected) => [
                <BulkStatusButton
                  {...confirmRefusal.confirmRefusals}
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
            confirmRefusal.column,
          ],
        },
        {
          key: "history",
          label: t("Historique"),
          query: {
            type: [ActionType.VALORIZE],
            status: [ActionStatus.CREATED],
            quantity_available: false,
          },
          emptyLabel: t("Aucun certificat n'a encore été entièrement cédé."),
          filters: [filters.year, filters.period, filters.origin_material],
          columns: [
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity_available,
          ],
        },
      ]}
    />
  )
}

export default CertificatesPage
