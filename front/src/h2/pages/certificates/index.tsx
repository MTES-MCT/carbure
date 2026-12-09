import { useTranslation } from "react-i18next"

import { compact } from "common/utils/collection"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { ActionsPage } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionStatus, ActionType } from "traceability/types"

const CertificatesPage = () => {
  const { t } = useTranslation()
  const actionColumns = useActionColumns()
  const actionFilters = useActionFilters()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const { canValidateCertificates } = useH2Permissions()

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
          filters: [actionFilters.year, actionFilters.period, filters.nature],
          columns: compact([
            columns.availableStatus,
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity_available,
            canValidateCertificates && columns.transfer,
          ]),
        },
        {
          key: "pending",
          label: t("En attente"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.PENDING],
          },
          emptyLabel: t("Aucune cession en attente."),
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
        {
          key: "history",
          label: t("Historique"),
          query: {
            type: [ActionType.VALORIZE],
            status: [ActionStatus.CREATED],
            quantity_available: false,
          },
          emptyLabel: t("Aucun certificat n'a encore été entièrement cédé."),
          filters: [actionFilters.year, actionFilters.period, filters.nature],
          columns: [
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity_available,
          ],
        },
      ]}
    />
  )
}

export default CertificatesPage
