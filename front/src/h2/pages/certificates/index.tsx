import { useTranslation } from "react-i18next"

import { Unit } from "common/types"
import { CertificatesPage } from "traceability/certificates"
import { ActionIndustry } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

import { useH2CertificatesPage } from "./use-h2-certificates-page"

const H2CertificatesPage = () => {
  const { t } = useTranslation()
  const certificates = useH2CertificatesPage()

  return (
    <CertificatesPage
      industry={ActionIndustry.H2}
      listTitle={t("Certificats disponibles")}
      detailTitle={t("Certificat d'hydrogène n˚")}
      fixedQuery={certificates.query}
      renderQuantityTotal={(count, total) =>
        t("{{count}} certificats pour un total de {{total}}", {
          count,
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        })
      }
      overrides={certificates.overrides}
      tabs={certificates.tabs}
    />
  )
}

export default H2CertificatesPage
