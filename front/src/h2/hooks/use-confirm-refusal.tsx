import { useLocation, useNavigate } from "react-router"
import { useTranslation } from "react-i18next"

import useEntity, { EntityManager } from "common/hooks/entity"
import { useCertificateNotices } from "h2/components/certificate-notice"
import { RejectedCertificatesNotice } from "h2/components/rejected-certificates-notice"
import {
  BulkStatusButtonProps,
  DeleteStatusButton,
} from "traceability/components/action-status-button"
import { ActionColumn } from "traceability/hooks/action-columns"
import { useActionStatusActions } from "traceability/hooks/use-action-status-actions"
import { Action, ActionStatus, ActionType } from "traceability/types"

// The emitter confirms a refusal so the parent quantity is released.
export function canConfirmRefusal(action: Action, entity: EntityManager) {
  return (
    action.type === ActionType.TRANSFER &&
    action.status === ActionStatus.REJECTED &&
    action.parent?.holder?.id === entity.id
  )
}

export function useConfirmRefusal() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const entity = useEntity()
  const notices = useCertificateNotices()
  const actions = useActionStatusActions()

  const closeDetail = () => navigate({ search: location.search, hash: "#" })

  const confirmRefusal = {
    ...actions.deleted,
    label: t("Confirmer le refus"),
    confirmTitle: t("Confirmer le refus"),
    confirmDescription: t(
      "Voulez-vous confirmer le refus de ce certificat ? Sa quantité vous sera recréditée."
    ),
    successMessage: (action: Action) =>
      notices.refusalConfirmed(action.carbure_id),
  }

  const column = {
    header: t("Actions"),
    condition: (current: EntityManager) => current.canWrite(),
    cell: (action: Action) => (
      <DeleteStatusButton
        action={action}
        confirm
        iconOnly
        canAssign={canConfirmRefusal}
        {...confirmRefusal}
      />
    ),
  } satisfies ActionColumn

  const renderDetailActions = (action: Action) =>
    entity.canWrite() && canConfirmRefusal(action, entity) ? (
      <DeleteStatusButton
        action={action}
        confirm
        onSuccess={closeDetail}
        canAssign={canConfirmRefusal}
        {...confirmRefusal}
      />
    ) : null

  const notice = (count: number) =>
    entity.canWrite() ? <RejectedCertificatesNotice count={count} /> : null

  const confirmRefusals: Omit<
    BulkStatusButtonProps,
    "selectedIds" | "industry"
  > = {
    kind: "deleted",
    confirm: true,
    label: t("Confirmer le refus"),
    confirmTitle: (total) => t("Confirmer les refus", { count: total }),
    confirmDescription: (total) =>
      t(
        "Voulez-vous confirmer le refus de {{count}} certificats ? Leur quantité vous sera recréditée.",
        { count: total }
      ),
    successMessage: (total) => notices.refusalsConfirmed(total),
  }

  return { column, renderDetailActions, notice, confirmRefusals }
}
