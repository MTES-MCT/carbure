import { ReactNode } from "react"

import { Button, ButtonProps } from "common/components/button2"
import { Confirm } from "common/components/dialog2"
import { IconName } from "common/components/icon"
import { useNotify, useNotifyError } from "common/components/notifications"
import { usePortal } from "common/components/portal"
import { useMutation } from "common/hooks/async"
import useEntity from "common/hooks/entity"
import { updateActionStatus } from "traceability/api"
import { QUERY_KEY } from "traceability/components/actions-page"
import { Action, ActionStatus } from "traceability/types"

export type StatusTexts = {
  label: string
  confirmTitle: string
  confirmDescription: string
  successMessage: ReactNode | ((action: Action) => ReactNode)
}

export type ActionStatusButtonProps = StatusTexts & {
  action: Action
  status: ActionStatus
  confirm?: boolean
  iconOnly?: boolean
  icon: IconName
  priority?: ButtonProps["priority"]
  onSuccess?: () => void
}

export type StatusVariantProps = Omit<
  ActionStatusButtonProps,
  "status" | "icon"
> & {
  icon?: IconName
}

export const ActionStatusButton = ({
  action,
  status,
  label,
  confirmTitle,
  confirmDescription,
  successMessage,
  confirm = false,
  iconOnly = false,
  icon,
  priority,
  onSuccess,
}: ActionStatusButtonProps) => {
  const entity = useEntity()
  const portal = usePortal()
  const notify = useNotify()
  const notifyError = useNotifyError()

  const mutation = useMutation(updateActionStatus, {
    invalidates: [QUERY_KEY],
    onError: (err) => notifyError(err),
  })

  if (!entity.canWrite()) return null

  const decide = () =>
    mutation.execute(entity.id, action.id, action.industry, status).then(() => {
      notify(
        typeof successMessage === "function"
          ? successMessage(action)
          : successMessage,
        { variant: "success" }
      )
      onSuccess?.()
    })

  const onClick = () => {
    if (!confirm) return decide()

    portal((close) => (
      <Confirm
        title={confirmTitle}
        description={confirmDescription}
        confirm={label}
        icon={icon}
        variant={priority}
        onConfirm={decide}
        onClose={close}
        hideCancel
      />
    ))
  }

  if (iconOnly) {
    return (
      <Button
        captive
        size="small"
        title={label}
        iconId={icon}
        priority={priority}
        loading={mutation.loading}
        onClick={onClick}
      />
    )
  }

  return (
    <Button
      iconId={icon}
      priority={priority}
      loading={mutation.loading}
      onClick={onClick}
    >
      {label}
    </Button>
  )
}

export const AcceptActionButton = ({
  icon = "ri-check-line",
  priority = "primary",
  ...props
}: StatusVariantProps) => (
  <ActionStatusButton
    status={ActionStatus.ACCEPTED}
    icon={icon}
    priority={priority}
    {...props}
  />
)

export const RejectActionButton = ({
  icon = "ri-close-line",
  priority = "primary",
  ...props
}: StatusVariantProps) => (
  <ActionStatusButton
    status={ActionStatus.REJECTED}
    icon={icon}
    priority={priority}
    {...props}
  />
)
