import { useTranslation } from "react-i18next"

import { useCertificates } from "h2/pages/certificates/certificate-page.hooks"
import { ActionsPage } from "traceability/components/actions-page"

const OperationsPage = () => {
  const { t } = useTranslation()
  const certificates = useCertificates()
  const { details } = certificates.columns
  const operationColumns = [
    certificates.columns.status,
    certificates.columns.carbureId,
    ...details,
    certificates.columns.quantity,
    certificates.columns.liableHolder,
  ]

  return (
    <ActionsPage
      {...certificates.page({
        listTitle: t("Opérations H2"),
        filters: [
          certificates.filters.year,
          certificates.filters.liableHolder,
          certificates.filters.period,
          certificates.filters.originMaterial,
        ],
        tabs: [
          {
            ...certificates.tabs.received([
              certificates.columns.status,
              certificates.columns.carbureId,
              ...details,
              certificates.columns.quantity,
              certificates.columns.sender,
            ]),
            filters: [
              certificates.filters.year,
              certificates.filters.sender,
              certificates.filters.period,
              certificates.filters.originMaterial,
            ],
          },
          certificates.tabs.sent(operationColumns),
          certificates.tabs.accepted(operationColumns),
          certificates.tabs.rejected(operationColumns),
          certificates.tabs.consumed(operationColumns),
        ],
      })}
    />
  )
}

export default OperationsPage
