import { useTranslation } from "react-i18next"

import { useCertificates } from "h2/pages/certificates/certificate-page.hooks"
import { ActionsPage } from "traceability/components/actions-page"

const AdminCertificatesPage = () => {
  const { t } = useTranslation()
  const certificates = useCertificates()
  const { details } = certificates.columns
  const cessionColumns = [
    certificates.columns.status,
    certificates.columns.carbureId,
    ...details,
    certificates.columns.quantity,
    certificates.columns.liableHolder,
  ]

  return (
    <ActionsPage
      {...certificates.page({
        listTitle: t("Certificats"),
        filters: [
          certificates.filters.year,
          certificates.filters.holder,
          certificates.filters.period,
          certificates.filters.originMaterial,
        ],
        tabs: [
          certificates.tabs.available(certificates.stationStock, [
            certificates.columns.availableStatus,
            certificates.columns.carbureId,
            certificates.columns.holder,
            ...details,
            certificates.columns.quantityAvailable,
          ]),
          certificates.tabs.pending(cessionColumns),
          certificates.tabs.accepted(cessionColumns),
          certificates.tabs.rejected(cessionColumns),
          certificates.tabs.history(certificates.stationStock, [
            certificates.columns.carbureId,
            certificates.columns.holder,
            ...details,
            certificates.columns.quantityAvailable,
          ]),
        ],
      })}
    />
  )
}

export default AdminCertificatesPage
