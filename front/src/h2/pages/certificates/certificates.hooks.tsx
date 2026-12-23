import { useTranslation } from "react-i18next"

import useEntity, { EntityManager } from "common/hooks/entity"
import { Unit } from "common/types"
import { useH2CertificateOverrides } from "h2/pages/certificates/hooks/use-h2-certificate-overrides"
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

  const overrides = useH2CertificateOverrides()
  const certificates = useCertificatesPage(overrides)

  const transferCommand = useTransferCertificateCommand()

  return {
    ...certificates,

    industry: ActionIndustry.H2,

    fixedQuery: getFixedQuery(entity),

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

function getFixedQuery(entity: EntityManager) {
  if (entity.isHRS) {
    return {
      type: [ActionType.VALORIZE],
      status: [ActionStatus.CREATED],
      side: ActionSide.recipient,
    }
  } else if (entity.isOperator) {
    return {
      type: [ActionType.TRANSFER],
      status: [ActionStatus.ACCEPTED],
      side: ActionSide.recipient,
    }
  } else if (entity.isAdmin || entity.isExternal) {
    return {
      type: [ActionType.VALORIZE, ActionType.TRANSFER],
      status: [ActionStatus.CREATED, ActionStatus.ACCEPTED],
    }
  } else {
    throw new Error("Entity type not supported")
  }
}
