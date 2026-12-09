import { useTranslation } from "react-i18next"

import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { ActionsPage } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionStatus, ActionType } from "traceability/types"

const AdminCertificatesPage = () => {
  const { t } = useTranslation()
  const actionColumns = useActionColumns()
  const actionFilters = useActionFilters()
  const { columns, filters, pageProps } = useCertificateOverrides()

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
          filters: [
            actionFilters.year,
            actionFilters.holder,
            actionFilters.period,
            filters.nature,
          ],
          columns: [
            columns.availableStatus,
            actionColumns.carbure_id,
            actionColumns.holder,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity_available,
          ],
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
            actionFilters.holder,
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
            actionFilters.holder,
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
            actionFilters.holder,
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
          filters: [
            actionFilters.year,
            actionFilters.holder,
            actionFilters.period,
            filters.nature,
          ],
          columns: [
            actionColumns.carbure_id,
            actionColumns.holder,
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

export default AdminCertificatesPage
