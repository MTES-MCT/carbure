import { useTranslation } from "react-i18next"

import { compact } from "common/utils/collection"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { ActionsPage } from "traceability/components/actions-page"
import { ActionSide, ActionStatus, ActionType } from "traceability/types"

const BalancePage = () => {
  const { t } = useTranslation()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const { canValidateCertificates } = useH2Permissions()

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
            canValidateCertificates && columns.transfer,
          ]),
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
