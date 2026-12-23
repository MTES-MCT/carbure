import { useLocation, useNavigate } from "react-router"

import Dialog from "common/components/dialog2/dialog"
import { useHashMatch } from "common/components/hash-route"
import Portal from "common/components/portal"
import { LoaderOverlay } from "common/components/scaffold"
import { useQuery } from "common/hooks/async"
import useEntity from "common/hooks/entity"

import { getActionDetail } from "traceability/api"
import { ActionCommands } from "traceability/components/actions-page/actions-page.types"
import { ActionCommandButtons } from "traceability/components/actions-page/action-command-buttons"
import { ActionForm } from "traceability/components/action-form"
import { ActionFieldset } from "traceability/hooks/action-fields"
import { ActionIndustry } from "traceability/types"

export type ActionModalProps = {
  title: string
  fieldsets: ActionFieldset[]
  industry: ActionIndustry
  commands?: ActionCommands
}

export const ActionModal = ({
  title,
  fieldsets,
  industry,
  commands,
}: ActionModalProps) => {
  const navigate = useNavigate()
  const location = useLocation()
  const entity = useEntity()
  const match = useHashMatch("action/:id")

  const actionResponse = useQuery(getActionDetail, {
    key: "traceability-action-detail",
    params: [entity.id, parseInt(match?.params.id ?? "", 10), industry],
  })

  const action = actionResponse.result?.data
  const visibleCommands = action
    ? commands?.filter(
        (command) => !command.hidden && (command.condition?.(action) ?? true)
      )
    : undefined

  const closeDialog = () => {
    navigate({ search: location.search, hash: "#" })
  }

  return (
    <Portal onClose={closeDialog}>
      <Dialog
        onClose={closeDialog}
        header={
          <Dialog.Title>
            {title}
            {action?.id ?? "..."}
          </Dialog.Title>
        }
        footer={
          action && visibleCommands?.length ? (
            <ActionCommandButtons action={action} commands={visibleCommands} />
          ) : undefined
        }
      >
        <ActionForm action={action} fieldsets={fieldsets} />

        {actionResponse.loading && <LoaderOverlay />}
      </Dialog>
    </Portal>
  )
}

export default ActionModal
