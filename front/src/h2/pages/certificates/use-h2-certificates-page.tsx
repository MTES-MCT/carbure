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

export function useH2CertificatesPage(): CertificatesPageProps {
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

  // Une station liste ses valorisations. Un redevable liste les cessions qu'il détient.
  const fixedQuery = entity.isHRS
    ? {
        type: [ActionType.VALORIZE],
        status: [ActionStatus.CREATED],
      }
    : {
        type: [ActionType.TRANSFER],
        status: [ActionStatus.ACCEPTED],
        side: ActionSide.recipient,
      }

  return {
    industry: ActionIndustry.H2,
    listTitle: t("Certificats disponibles"),
    detailTitle: t("Certificat d'hydrogène n˚"),
    fixedQuery,
    filters: certificates.defaultFilters,
    fieldsets: certificates.fieldsets,
    renderQuantityTotal: (count, total) =>
      t("{{count}} certificats pour un total de {{total}}", {
        count,
        total: formatUnitActionDecimal(total ?? 0, Unit.kg),
      }),
    tabs: [
      {
        ...certificates.tabs.available,
        commands: canTransferCertificates ? transfer : undefined,
      },
      certificates.tabs.history,
    ],
  }
}
