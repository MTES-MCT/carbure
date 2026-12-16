import { useTranslation } from "react-i18next"

import { Unit } from "common/types"
import { useH2CertificateOverrides } from "h2/hooks/use-h2-certificate-overrides"
import { CertificatesPage } from "traceability/certificates"
import { ActionIndustry, ActionStatus, ActionType } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

const AdminCertificatesPage = () => {
  const { t } = useTranslation()
  const overrides = useH2CertificateOverrides()

  return (
    <CertificatesPage
      industry={ActionIndustry.H2}
      listTitle={t("Certificats")}
      detailTitle={t("Certificat d'hydrogène n˚")}
      // Pas encore de requête pour les certificats disponibles de tout le monde.
      fixedQuery={{
        type: [ActionType.VALORIZE],
        status: [ActionStatus.CREATED],
      }}
      overrides={overrides}
      renderQuantityTotal={(count, total) =>
        t("{{count}} certificats pour un total de {{total}}", {
          count,
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        })
      }
    />
  )
}

export default AdminCertificatesPage
