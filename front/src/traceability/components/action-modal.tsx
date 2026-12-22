import { ReactNode } from "react"
import { useLocation, useNavigate } from "react-router"

import Dialog from "common/components/dialog2/dialog"
import { useHashMatch } from "common/components/hash-route"
import Portal from "common/components/portal"
import { LoaderOverlay } from "common/components/scaffold"
import { useQuery } from "common/hooks/async"
import useEntity from "common/hooks/entity"

import { getActionDetail } from "traceability/api"
import { ActionForm } from "traceability/components/action-form"
import { ActionEmissionReductions } from "traceability/components/action-emission-reductions"
import { ActionFieldset } from "traceability/hooks/action-fields"
import { Action, ActionEmissionField, ActionIndustry } from "traceability/types"

export type ActionModalProps = {
  title: string
  fieldsets: ActionFieldset[]
  emissionFields?: readonly ActionEmissionField[]
  industry: ActionIndustry
  renderDetailActions?: (action: Action) => ReactNode
}

export const ActionModal = ({
  title,
  fieldsets,
  emissionFields,
  industry,
  renderDetailActions,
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

  const closeDialog = () => {
    navigate({ search: location.search, hash: "#" })
  }

  return (
    <Portal onClose={closeDialog}>
      <Dialog
        onClose={closeDialog}
        header={
          <Dialog.Title>
            {title} {action?.carbure_id ?? "..."}
          </Dialog.Title>
        }
        footer={
          action && renderDetailActions
            ? renderDetailActions(action) || undefined
            : undefined
        }
      >
        <ActionForm action={action} fieldsets={fieldsets}>
          {action && (
            <ActionEmissionReductions
              action={action}
              emissionFields={emissionFields}
            />
          )}
        </ActionForm>

        {actionResponse.loading && <LoaderOverlay />}
      </Dialog>
    </Portal>
  )
}

export default ActionModal
