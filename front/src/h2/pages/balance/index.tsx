import { useTranslation } from "react-i18next"

import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { ActionsPage } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"

const BalancePage = () => {
  const { t } = useTranslation()
  const actionColumns = useActionColumns()
  const actionFilters = useActionFilters()
  const { columns, filters, pageProps } = useCertificateOverrides()

  return (
    <ActionsPage
      {...pageProps}
      listTitle={t("Solde H2")}
      tabs={[
        {
          key: "available",
          label: t("Disponibles"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.ACCEPTED],
            side: ActionSide.recipient,
            quantity_available: true,
          },
          emptyLabel: t("Aucun certificat disponible."),
          filters: [actionFilters.year, actionFilters.period, filters.nature],
          columns: [
            columns.availableStatus,
            actionColumns.carbure_id,
            columns.nature,
            actionColumns.period,
            actionColumns.total_emissions,
            actionColumns.quantity_available,
          ],
        },
        {
          key: "history",
          label: t("Historique"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.ACCEPTED],
            side: ActionSide.recipient,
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

export default BalancePage
