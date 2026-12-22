import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { Unit } from "common/types"
import { useH2CertificateOverrides } from "h2/hooks/use-h2-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateButton } from "h2/pages/certificates/components/transfer-certificate-dialog"
import {
  CertificatesPageProps,
  useCertificatesPage,
} from "traceability/certificates"
import {
  Action,
  ActionIndustry,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

export function useH2CertificatesPage() {
  const { t } = useTranslation()
  const routes = useRoutes()
  const entity = useEntity()
  const { canTransferCertificates } = useH2Permissions()
  const certificates = useCertificatesPage(useH2CertificateOverrides())

  const transfer = (action: Action) => (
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
  )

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

    detailTitle: t("Certificat d'hydrogène n˚"),

    tabs: certificates.tabs?.map((tab) =>
      tab.key === "available"
        ? { ...tab, commands: canTransferCertificates ? transfer : undefined }
        : tab
    ),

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
