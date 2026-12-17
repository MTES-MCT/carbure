import { ReactNode } from "react"

import { Button, ButtonProps } from "common/components/button2"
import { Confirm } from "common/components/dialog2"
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

type ButtonFields = Pick<
  ButtonProps,
  "iconId" | "priority" | "title" | "children"
>

export type ActionStatusButtonProps = StatusTexts &
  ButtonFields & {
    action: Action
    status: ActionStatus
    confirm?: boolean
    onSuccess?: () => void
  }

export type StatusVariantProps = Omit<ActionStatusButtonProps, "status">

export const ActionStatusButton = ({
  action,
  status,
  label,
  confirmTitle,
  confirmDescription,
  successMessage,
  confirm = false,
  onSuccess,
  ...buttonProps
}: ActionStatusButtonProps) => {
  const entity = useEntity()
  const portal = usePortal()
  const notify = useNotify()
  const notifyError = useNotifyError()

  const mutation = useMutation(updateActionStatus, {
    invalidates: [QUERY_KEY],
    onError: (err) => notifyError(err),
    onSuccess: () => {
      notify(
        typeof successMessage === "function"
          ? successMessage(action)
          : successMessage,
        { variant: "success" }
      )
      onSuccess?.()
    },
  })

  if (!entity.canWrite()) return null

  const decide = () =>
    mutation.execute(entity.id, action.id, action.industry, status)

  const onClick = async () => {
    if (!confirm) return decide()

    await portal((close) => (
      <Confirm
        title={confirmTitle}
        description={confirmDescription}
        confirm={label}
        icon={buttonProps.iconId}
        variant={buttonProps.priority}
        onConfirm={decide}
        onClose={close}
        hideCancel
      />
    ))
  }

  return (
    <Button
      {...({
        ...buttonProps,
        loading: mutation.loading,
        onClick,
      } as ButtonProps)}
    >
      {buttonProps.children ?? label}
    </Button>
  )
}

export const AcceptActionButton = ({
  iconId = "ri-check-line",
  priority = "primary",
  ...props
}: StatusVariantProps) => (
  <ActionStatusButton
    status={ActionStatus.ACCEPTED}
    iconId={iconId}
    priority={priority}
    {...props}
  />
)

export const RejectActionButton = ({
  iconId = "ri-close-line",
  priority = "primary",
  ...props
}: StatusVariantProps) => (
  <ActionStatusButton
    status={ActionStatus.REJECTED}
    iconId={iconId}
    priority={priority}
    {...props}
  />
)
