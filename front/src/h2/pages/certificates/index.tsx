import { useTranslation } from "react-i18next"

import { compact } from "common/utils/collection"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { ActionsPage } from "traceability/components/actions-page"
import { ActionStatus, ActionType } from "traceability/types"

const CertificatesPage = () => {
  const { t } = useTranslation()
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
          key: "pending",
          label: t("En attente"),
          query: {
            type: [ActionType.TRANSFER],
            status: [ActionStatus.PENDING],
          },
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
          },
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
