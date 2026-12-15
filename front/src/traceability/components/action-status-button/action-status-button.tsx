import { ReactNode } from "react"

import { Button, ButtonProps } from "common/components/button2"
import { Confirm } from "common/components/dialog2"
import { IconName } from "common/components/icon"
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

export const STATUS_BUTTON = {
  accept: {
    status: ActionStatus.ACCEPTED,
    icon: "ri-check-line",
    priority: "primary",
  },
  reject: {
    status: ActionStatus.REJECTED,
    icon: "ri-close-line",
    priority: "primary",
  },
  deleted: {
    status: ActionStatus.DELETED,
    icon: "ri-arrow-go-back-line",
    priority: "primary",
  },
} as const

export type StatusButtonKind = keyof typeof STATUS_BUTTON

// The shared gate is the write right. A module passes canAssign for its own rule.
export function canAssignActionStatus(_action: Action, entity: EntityManager) {
  return entity.canWrite()
}

export type ActionStatusButtonProps = Omit<
  Partial<ActionStatusActionTexts>,
  "successMessage"
> & {
  // A string, or a message built from the certificate that was just updated.
  successMessage?: ReactNode | ((action: Action) => ReactNode)
  action: Action
  // Ask for confirmation before changing the status.
  confirm?: boolean
  // Icon button, for a table cell. A labeled button otherwise.
  iconOnly?: boolean
  // Replaces the icon of this status. The confirm dialog uses the same one.
  icon?: IconName
  priority?: ButtonProps["priority"]
  onSuccess?: () => void
  canAssign?: (action: Action, entity: EntityManager) => boolean
}

const ActionStatusButton = ({
  kind,
  action,
  confirm = false,
  iconOnly = false,
  icon,
  priority,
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
  const {
    status,
    icon: defaultIcon,
    priority: defaultPriority,
  } = STATUS_BUTTON[kind]
  const buttonIcon = icon ?? defaultIcon
  const buttonPriority = priority ?? defaultPriority

  const mutation = useMutation(updateActionStatus, {
    invalidates: [QUERY_KEY],
    onError: (err) => notifyError(err),
  })

  if (!entity.canWrite() || !canAssign(action, entity)) return null

  const decide = () =>
    mutation.execute(entity.id, action.id, action.industry, status).then(() => {
      notify(
        typeof copy.successMessage === "function"
          ? copy.successMessage(action)
          : copy.successMessage,
        { variant: "success" }
      )
      onSuccess?.()
    })

  const onClick = () => {
    if (!confirm) return decide()

    portal((close) => (
      <Confirm
        title={copy.confirmTitle}
        description={copy.confirmDescription}
        confirm={copy.label}
        icon={buttonIcon}
        variant={buttonPriority}
        onConfirm={decide}
        onClose={close}
        hideCancel
      />
    ))
  }

  return (
    <Button
      captive={iconOnly}
      size={iconOnly ? "small" : undefined}
      title={iconOnly ? copy.label : undefined}
      iconId={buttonIcon}
      priority={buttonPriority}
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

export const DeleteStatusButton = (props: ActionStatusButtonProps) => (
  <ActionStatusButton kind="deleted" {...props} />
)
