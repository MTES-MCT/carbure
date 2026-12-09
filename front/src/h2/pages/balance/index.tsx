import { useTranslation } from "react-i18next"

import { useCertificates } from "h2/pages/certificates/certificate-page.hooks"
import { ActionsPage } from "traceability/components/actions-page"
import {
  ActionQuery,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"

// Only transfers this liable still holds. A transfer they sent stays with the recipient.
const LIABLE_STOCK: Partial<ActionQuery> = {
  type: [ActionType.TRANSFER],
  status: [ActionStatus.ACCEPTED],
  side: ActionSide.recipient,
}

const BalancePage = () => {
  const { t } = useTranslation()
  const certificates = useCertificates()
  const { details } = certificates.columns

  return (
    <ActionsPage
      {...certificates.page({
        listTitle: t("Solde H2"),
        filters: [
          certificates.filters.year,
          certificates.filters.period,
          certificates.filters.originMaterial,
        ],
        tabs: [
          certificates.tabs.available(LIABLE_STOCK, [
            certificates.columns.availableStatus,
            certificates.columns.carbureId,
            ...details,
            certificates.columns.quantityAvailable,
          ]),
          certificates.tabs.history(LIABLE_STOCK, [
            certificates.columns.carbureId,
            ...details,
            certificates.columns.quantityAvailable,
          ]),
        ],
      })}
    />
  )
}

export default BalancePage
