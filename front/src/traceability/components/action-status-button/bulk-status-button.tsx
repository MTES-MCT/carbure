import { ReactNode } from "react"

import { ButtonProps } from "common/components/button2"
import { TopActionsButton } from "common/components/table2"
import { Confirm } from "common/components/dialog2"
import { IconName } from "common/components/icon"
import { useNotify, useNotifyError } from "common/components/notifications"
import { usePortal } from "common/components/portal"
import { useMutation } from "common/hooks/async"
import useEntity from "common/hooks/entity"
import { updateActionsStatus } from "traceability/api"
import { QUERY_KEY } from "traceability/components/actions-page"
import { ActionIndustry } from "traceability/types"

import { STATUS_BUTTON, StatusButtonKind } from "./action-status-button"

const TOP_ACTION_COLOR = {
  accept: "success",
  reject: "danger",
  deleted: "success",
} as const satisfies Record<StatusButtonKind, "success" | "danger">

export type BulkStatusButtonProps = {
  kind: StatusButtonKind
  label: string
  confirmTitle: (count: number) => string
  confirmDescription: (count: number) => string
  successMessage: (count: number) => ReactNode
  confirm?: boolean
  icon?: IconName
  priority?: ButtonProps["priority"]
  selectedIds: number[]
  industry: ActionIndustry
}

export const BulkStatusButton = ({
  kind,
  label,
  confirmTitle,
  confirmDescription,
  successMessage,
  confirm,
  icon,
  priority,
  selectedIds,
  industry,
}: BulkStatusButtonProps) => {
  const entity = useEntity()
  const portal = usePortal()
  const notify = useNotify()
  const notifyError = useNotifyError()
  const {
    status,
    icon: defaultIcon,
    priority: defaultPriority,
  } = STATUS_BUTTON[kind]
  const buttonIcon = icon ?? defaultIcon
  const buttonPriority = priority ?? defaultPriority

  const mutation = useMutation(updateActionsStatus, {
    invalidates: [QUERY_KEY],
    onError: (err) => notifyError(err),
  })

  if (!entity.canWrite() || selectedIds.length === 0) return null

  const decide = () =>
    mutation
      .execute(entity.id, industry, status, selectedIds)
      .then((result) => {
        notify(successMessage(result.data?.count ?? selectedIds.length), {
          variant: "success",
        })
      })

  const onClick = () => {
    if (!confirm) return decide()

    portal((close) => (
      <Confirm
        title={confirmTitle(selectedIds.length)}
        description={confirmDescription(selectedIds.length)}
        confirm={label}
        icon={buttonIcon}
        variant={buttonPriority}
        onConfirm={decide}
        onClose={close}
        hideCancel
      />
    ))
  }

  return (
    <TopActionsButton
      iconId={buttonIcon}
      priority={priority ?? "tertiary no outline"}
      colorVariant={TOP_ACTION_COLOR[kind]}
      loading={mutation.loading}
      onClick={onClick}
    >
      {label}
    </TopActionsButton>
  )
}
