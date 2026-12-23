import { useTranslation } from "react-i18next"

import { usePortal } from "common/components/portal"
import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateDialog } from "h2/pages/certificates/components/transfer-certificate-dialog"
import type { ActionCommand } from "traceability/components/actions-page/actions-page.types"
import { Action } from "traceability/types"

export function useTransferCertificateCommand(): ActionCommand {
  const { t } = useTranslation()
  const entity = useEntity()
  const routes = useRoutes()
  const { canTransferCertificates } = useH2Permissions()

  const portal = usePortal()

  const getLotPath = (action: Action) => {
    if (!entity.isHRS || !action.parent) return undefined
    const year = new Date(action.parent.working_date).getFullYear()
    return routes.HYDROGEN(year).LOT(action.parent.id)
  }

  return {
    key: "transfer",
    label: t("Céder"),
    icon: "ri-send-plane-line",
    hidden: !canTransferCertificates,

    condition: (action) => Number(action.quantity_available) > 0,

    onAction: (action) =>
      portal((close) => (
        <TransferCertificateDialog
          action={action}
          onClose={close}
          lotPath={getLotPath(action)}
        />
      )),
  }
}
