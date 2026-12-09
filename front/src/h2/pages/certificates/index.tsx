import { useTranslation } from "react-i18next"

import { compact } from "common/utils/collection"
import { ActionsPage } from "traceability/components/actions-page"

import { useCertificates } from "./certificate-page.hooks"

const CertificatesPage = () => {
  const { t } = useTranslation()
  const certificates = useCertificates()

  const { details } = certificates.columns
  const stockFilters = [
    certificates.filters.year,
    certificates.filters.period,
    certificates.filters.originMaterial,
  ]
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
          certificates.filters.liableHolder,
          certificates.filters.period,
          certificates.filters.originMaterial,
        ],
        tabs: [
          {
            ...certificates.tabs.available(
              certificates.stationStock,
              compact([
                certificates.columns.availableStatus,
                certificates.columns.carbureId,
                ...details,
                certificates.columns.quantityAvailable,
                certificates.columns.transfer,
              ])
            ),
            filters: stockFilters,
          },
          certificates.tabs.pending(cessionColumns),
          certificates.tabs.accepted(cessionColumns),
          certificates.tabs.rejected(cessionColumns),
          {
            ...certificates.tabs.history(certificates.stationStock, [
              certificates.columns.carbureId,
              ...details,
              certificates.columns.quantityAvailable,
            ]),
            filters: stockFilters,
          },
        ],
      })}
    />
  )
}

export default CertificatesPage
