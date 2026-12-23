import { useLocation, useNavigate } from "react-router"
import { useTranslation } from "react-i18next"

import { Confirm } from "common/components/dialog2"
import { useNotify, useNotifyError } from "common/components/notifications"
import { usePortal } from "common/components/portal"
import { useMutation } from "common/hooks/async"
import useEntity from "common/hooks/entity"

import { deleteAction } from "traceability/api"
import { QUERY_KEY } from "traceability/components/actions-page"
import type { ActionCommand } from "traceability/components/actions-page/actions-page.types"
import { ActionStatus, ActionType } from "traceability/types"

const DELETABLE_STATUSES: Set<ActionStatus> = new Set([
  ActionStatus.PENDING,
  ActionStatus.REJECTED,
])

export function useDeleteActionCommand(): ActionCommand {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const entity = useEntity()

  const portal = usePortal()
  const notify = useNotify()
  const notifyError = useNotifyError()

  const deletion = useMutation(deleteAction, {
    invalidates: [QUERY_KEY],

    onSuccess: () => {
      notify(t("Le lot a bien été supprimé."), { variant: "success" })
      navigate({ search: location.search, hash: "#" })
    },

    onError: (err) => notifyError(err),
  })

  return {
    key: "delete",
    label: t("Supprimer"),
    icon: "fr-icon-close-line",
    customPriority: "danger",
    hidden: !(entity.isHRS && entity.canWrite()),

    condition: (action) =>
      action.type === ActionType.CONSUME &&
      action.status != null &&
      DELETABLE_STATUSES.has(action.status),

    onAction: (action) =>
      portal((close) => (
        <Confirm
          title={t("Supprimer le lot")}
          description={t("Voulez-vous supprimer le lot {{id}} ?", {
            id: action.carbure_id,
          })}
          confirm={t("Supprimer")}
          icon="fr-icon-close-line"
          customVariant="danger"
          hideCancel
          onConfirm={() =>
            deletion.execute(entity.id, action.id, action.industry)
          }
          onClose={close}
        />
      )),
  }
}
