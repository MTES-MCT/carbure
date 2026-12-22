import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { Unit } from "common/types"
import { useH2CertificateOverrides } from "h2/hooks/use-h2-certificate-overrides"
import { useTransferCertificateCommand } from "h2/pages/certificates/hooks/use-transfer-certificate-command"
import {
  CertificatesPageProps,
  useCertificatesPage,
} from "traceability/certificates"
import {
  ActionIndustry,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

export function useH2CertificatesPage() {
  const { t } = useTranslation()
  const entity = useEntity()
  const certificates = useCertificatesPage(useH2CertificateOverrides())
  const transferCommand = useTransferCertificateCommand()

  return {
    ...certificates,

    industry: ActionIndustry.H2,

    fixedQuery: entity.isHRS
      ? {
          type: [ActionType.VALORIZE],
          status: [ActionStatus.CREATED],
        }
      : {
          type: [ActionType.TRANSFER],
          status: [ActionStatus.ACCEPTED],
          side: ActionSide.recipient,
        },

    listTitle: t("Certificats d'hydrogène"),
    detailTitle: t("Certificat d'hydrogène n˚"),

    commands: [transferCommand],

    renderQuantityTotal: (count, total, available) =>
      t(
        "{{count}} certificats, {{available}} restants pour un total de {{total}}",
        {
          count,
          available: formatUnitActionDecimal(available ?? 0, Unit.kg),
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        }
      ),
  } satisfies CertificatesPageProps
}
