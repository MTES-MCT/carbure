import { Button } from "common/components/button2"
import { Confirm } from "common/components/dialog2"
import { useNotify, useNotifyError } from "common/components/notifications"
import { usePortal } from "common/components/portal"
import { useMutation } from "common/hooks/async"
import useEntity, { EntityManager } from "common/hooks/entity"
import { updateActionStatus } from "traceability/api"
import { QUERY_KEY } from "traceability/components/actions-page"
import {
  ActionStatusActionTexts,
  useActionStatusActions,
} from "traceability/hooks/use-action-status-actions"
import { Action, ActionStatus } from "traceability/types"

const STATUS_BUTTON = {
  accept: {
    status: ActionStatus.ACCEPTED,
    icon: "ri-check-line",
    priority: "primary",
  },
  reject: {
    status: ActionStatus.REJECTED,
    icon: "ri-close-line",
    priority: "secondary",
  },
} as const

type StatusButtonKind = keyof typeof STATUS_BUTTON

// The shared gate is the write right. A module passes canAssign for its own rule.
export function canAssignActionStatus(_action: Action, entity: EntityManager) {
  return entity.canWrite()
}

export type ActionStatusButtonProps = Partial<ActionStatusActionTexts> & {
  action: Action
  // Ask for confirmation before changing the status.
  confirm?: boolean
  // Icon button, for a table cell. A labeled button otherwise.
  iconOnly?: boolean
  onSuccess?: () => void
  canAssign?: (action: Action, entity: EntityManager) => boolean
}

const ActionStatusButton = ({
  kind,
  action,
  confirm = false,
  iconOnly = false,
  onSuccess,
  canAssign = canAssignActionStatus,
  ...texts
}: ActionStatusButtonProps & { kind: StatusButtonKind }) => {
  const entity = useEntity()
  const portal = usePortal()
  const notify = useNotify()
  const notifyError = useNotifyError()
  const defaults = useActionStatusActions()[kind]
  const copy = { ...defaults, ...defined(texts) }
  const { status, icon, priority } = STATUS_BUTTON[kind]

  const mutation = useMutation(updateActionStatus, {
    invalidates: [QUERY_KEY],
    onError: (err) => notifyError(err),
  })

  if (!entity.canWrite() || !canAssign(action, entity)) return null

  const decide = () =>
    mutation.execute(entity.id, action.id, action.industry, status).then(() => {
      notify(copy.successMessage, { variant: "success" })
      onSuccess?.()
    })

  const onClick = () => {
    if (!confirm) return decide()

    portal((close) => (
      <Confirm
        title={copy.confirmTitle}
        description={copy.confirmDescription}
        confirm={copy.label}
        icon={icon}
        variant={priority}
        onConfirm={decide}
        onClose={close}
      />
    ))
  }

  return (
    <Button
      captive={iconOnly}
      size={iconOnly ? "small" : undefined}
      title={iconOnly ? copy.label : undefined}
      iconId={icon}
      priority={priority}
      loading={mutation.loading}
      onClick={onClick}
    >
      {iconOnly ? undefined : copy.label}
    </Button>
  )
}

function defined<T extends object>(value: T) {
  return Object.fromEntries(
    Object.entries(value).filter(([, entry]) => entry !== undefined)
  ) as Partial<T>
}

export const AcceptActionButton = (props: ActionStatusButtonProps) => (
  <ActionStatusButton kind="accept" {...props} />
)

export const RejectActionButton = (props: ActionStatusButtonProps) => (
  <ActionStatusButton kind="reject" {...props} />
)
