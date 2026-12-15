import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { compact } from "common/utils/collection"
import { TransferCertificateButton } from "h2/components/transfer-certificate-dialog"
import { useCertificateOverrides } from "h2/hooks/use-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { ActionsPage } from "traceability/components/actions-page"
import {
  Action,
  ActionQuery,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"

const BalancePage = () => {
  const { t } = useTranslation()
  const entity = useEntity()
  const routes = useRoutes()
  const { columns, filters, pageProps } = useCertificateOverrides()
  const { canValidateCertificates } = useH2Permissions()

  const transferColumn = {
    ...columns.transfer,
    cell: (action: Action) => (
      <TransferCertificateButton
        action={action}
        lotPath={
          entity.isHRS && action.parent
            ? routes
                .HYDROGEN(new Date(action.parent.working_date).getFullYear())
                .LOT(action.parent.id)
            : undefined
        }
      />
    ),
  }

  const stockQuery: Partial<ActionQuery> = entity.isHRS
    ? {
        type: [ActionType.VALORIZE],
        status: [ActionStatus.CREATED],
      }
    : {
        type: [ActionType.TRANSFER],
        status: [ActionStatus.ACCEPTED],
        side: ActionSide.recipient,
      }

  const sharedColumns = compact([
    columns.carbure_id,
    !entity.isHRS && columns.sender,
    columns.previous_material,
    columns.period,
    columns.total_emissions,
    columns.quantity_available,
  ])

  return (
    <ActionsPage
      {...pageProps}
      listTitle={t("Certificats")}
      fixedQuery={{}}
      filters={compact([
        filters.year,
        filters.period,
        filters.origin_material,
        !entity.isHRS && filters.sender,
      ])}
      columns={[]}
      tabs={[
        {
          key: "available",
          label: t("Disponibles"),
          query: { ...stockQuery, quantity_available: true },
          emptyLabel: t("Aucun certificat disponible."),
          columns: compact([
            columns.availableStatus,
            ...sharedColumns,
            canValidateCertificates && transferColumn,
          ]),
        },
        {
          key: "emptied",
          label: t("Vidés"),
          query: { ...stockQuery, quantity_available: false },
          emptyLabel: t("Aucun certificat vidé."),
          columns: [columns.emptiedStatus, ...sharedColumns],
        },
      ]}
    />
  )
}

export default BalancePage
