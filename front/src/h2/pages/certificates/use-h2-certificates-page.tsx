import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { useH2CertificateOverrides } from "h2/hooks/use-h2-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateButton } from "h2/pages/certificates/components/transfer-certificate-dialog"
import { useCertificatesPage } from "traceability/certificates"
import {
  Action,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"

export function useH2CertificatesPage() {
  const routes = useRoutes()
  const entity = useEntity()
  const { canTransferCertificates } = useH2Permissions()
  const overrides = useH2CertificateOverrides()
  const certificates = useCertificatesPage(overrides)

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
  const query = entity.isHRS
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
    overrides,
    query,
    tabs: [
      {
        ...certificates.tabs.available,
        commands: canTransferCertificates ? transfer : undefined,
      },
      certificates.tabs.history,
    ],
  }
}
