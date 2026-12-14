import { useTranslation } from "react-i18next"

import { compact } from "common/utils/collection"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { ActionsPage } from "traceability/components/actions-page"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"
import { useBalanceColumns } from "./balance.hooks"

const BalancePage = () => {
  const { t } = useTranslation()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const { canValidateCertificates } = useH2Permissions()
  const { consumedStatus, actionsColumn } = useBalanceColumns()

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
          filters: [filters.year, filters.period, filters.origin_material],
          columns: compact([
            columns.availableStatus,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity_available,
            canValidateCertificates && actionsColumn,
          ]),
        },
        {
          key: "consumed",
          label: t("Consommés"),
          query: {
            type: [ActionType.RETIRE],
            status: [ActionStatus.ACCEPTED],
            side: ActionSide.recipient,
          },
          emptyLabel: t("Aucun certificat de consommation."),
          filters: [filters.year, filters.period, filters.origin_material],
          columns: [
            consumedStatus,
            columns.carbure_id,
            columns.previous_material,
            columns.period,
            columns.total_emissions,
            columns.quantity,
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
          emptyLabel: t(
            "Aucun certificat n'a encore été entièrement cédé ou consommé."
          ),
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

export default BalancePage
