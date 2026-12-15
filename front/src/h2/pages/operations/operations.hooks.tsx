import { useLocation, useNavigate } from "react-router"
import { useTranslation } from "react-i18next"

import { Row } from "common/components/scaffold"
import useEntity, { EntityManager } from "common/hooks/entity"
import { useCertificateNotices } from "h2/components/certificate-notice"
import { useCancelTransfer } from "h2/hooks/use-cancel-transfer"
import {
  canConfirmRefusal,
  useConfirmRefusal,
} from "h2/hooks/use-confirm-refusal"
import {
  AcceptActionButton,
  RejectActionButton,
} from "traceability/components/action-status-button"
import { ActionColumn } from "traceability/hooks/action-columns"
import { useActionStatusActions } from "traceability/hooks/use-action-status-actions"
import { Action, ActionStatus, ActionType } from "traceability/types"

// The liable holder decides a transfer that is still pending.
function canDecideCertificate(action: Action, entity: EntityManager) {
  return (
    action.type === ActionType.TRANSFER &&
    action.status === ActionStatus.PENDING &&
    action.holder.id === entity.id
  )
}

export function useOperationsActions() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const entity = useEntity()
  const notices = useCertificateNotices()
  const actions = useActionStatusActions()
  const confirmRefusal = useConfirmRefusal()
  const cancelTransfer = useCancelTransfer()

  const closeDetail = () => navigate({ search: location.search, hash: "#" })

  const accept = {
    ...actions.accept,
    confirmTitle: t("Accepter le certificat"),
    confirmDescription: t("Voulez-vous accepter ce certificat ?"),
    successMessage: (action: Action) =>
      notices.accepted(action.id, action.carbure_id),
  }
  const reject = {
    ...actions.reject,
    confirmTitle: t("Refuser le certificat"),
    confirmDescription: t("Voulez-vous refuser ce certificat ?"),
    successMessage: t("Le certificat a bien été refusé."),
  }

  const decisionColumn = {
    header: t("Actions"),
    condition: (current: EntityManager) => current.canWrite(),
    cell: (action: Action) => (
      <Row gap="sm">
        <AcceptActionButton
          action={action}
          confirm
          iconOnly
          canAssign={canDecideCertificate}
          {...accept}
        />
        <RejectActionButton
          action={action}
          confirm
          iconOnly
          canAssign={canDecideCertificate}
          priority="secondary"
          {...reject}
        />
      </Row>
    ),
  } satisfies ActionColumn

  const renderReceivedDetail = (action: Action) =>
    entity.canWrite() && canDecideCertificate(action, entity) ? (
      <>
        <AcceptActionButton
          action={action}
          onSuccess={closeDetail}
          canAssign={canDecideCertificate}
          {...accept}
        />
        <RejectActionButton
          action={action}
          onSuccess={closeDetail}
          canAssign={canDecideCertificate}
          priority="secondary"
          {...reject}
        />
      </>
    ) : null

  const sentColumn = {
    header: t("Actions"),
    condition: (current: EntityManager) => current.canWrite(),
    cell: (action: Action) => {
      if (canConfirmRefusal(action, entity))
        return confirmRefusal.column.cell(action)
      return cancelTransfer.column.cell(action)
    },
  } satisfies ActionColumn

  const renderSentDetail = (action: Action) => {
    if (canConfirmRefusal(action, entity)) {
      return confirmRefusal.renderDetailActions(action)
    }
    return cancelTransfer.renderDetailActions(action)
  }

  const renderAllDetail = (action: Action) => (
    <>
      {renderReceivedDetail(action)}
      {renderSentDetail(action)}
    </>
  )

  return {
    renderAllDetail,
    decisionColumn,
    renderReceivedDetail,
    sentColumn,
    renderSentDetail,
    confirmRefusals: confirmRefusal.confirmRefusals,
  }
}
