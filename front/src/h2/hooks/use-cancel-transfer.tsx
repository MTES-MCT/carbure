import { useLocation, useNavigate } from "react-router"
import { useTranslation } from "react-i18next"

import useEntity, { EntityManager } from "common/hooks/entity"
import { useCertificateNotices } from "h2/components/certificate-notice"
import { DeleteStatusButton } from "traceability/components/action-status-button"
import { ActionColumn } from "traceability/hooks/action-columns"
import { useActionStatusActions } from "traceability/hooks/use-action-status-actions"
import { Action, ActionStatus, ActionType } from "traceability/types"

// The emitter withdraws a transfer that the recipient has not decided yet.
export function canCancelTransfer(action: Action, entity: EntityManager) {
  return (
    action.type === ActionType.TRANSFER &&
    action.status === ActionStatus.PENDING &&
    action.parent?.holder?.id === entity.id &&
    action.holder.id !== entity.id
  )
}

export function useCancelTransfer() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const entity = useEntity()
  const notices = useCertificateNotices()
  const actions = useActionStatusActions()

  const closeDetail = () => navigate({ search: location.search, hash: "#" })

  const cancelTransfer = {
    ...actions.deleted,
    label: t("Annuler l'envoi"),
    confirmTitle: t("Annuler l'envoi"),
    confirmDescription: t(
      "Voulez-vous annuler l'envoi de ce certificat ? Sa quantité vous sera rendue."
    ),
    successMessage: (action: Action) => notices.cancelled(action.carbure_id),
    icon: "ri-close-line" as const,
  }

  const column = {
    header: t("Actions"),
    condition: (current: EntityManager) => current.canWrite(),
    cell: (action: Action) => (
      <DeleteStatusButton
        action={action}
        confirm
        iconOnly
        canAssign={canCancelTransfer}
        priority="secondary"
        {...cancelTransfer}
      />
    ),
  } satisfies ActionColumn

  const renderDetailActions = (action: Action) =>
    entity.canWrite() && canCancelTransfer(action, entity) ? (
      <DeleteStatusButton
        action={action}
        confirm
        onSuccess={closeDetail}
        canAssign={canCancelTransfer}
        priority="secondary"
        {...cancelTransfer}
      />
    ) : null

  return { column, renderDetailActions }
}
