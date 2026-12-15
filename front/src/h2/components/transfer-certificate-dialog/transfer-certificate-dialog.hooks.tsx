import { useForm } from "common/components/form2"
import { useNotify, useNotifyError } from "common/components/notifications"
import { useMutation } from "common/hooks/async"
import useEntity from "common/hooks/entity"
import { useCertificateNotices } from "h2/components/certificate-notice"
import { EntityPreview } from "common/types"
import { createAction } from "traceability/api"
import { QUERY_KEY } from "traceability/components/actions-page"
import { Action, ActionStatus, ActionType } from "traceability/types"

export type TransferCertificateForm = {
  quantity?: string
  holder?: EntityPreview
}

export function useTransferCertificateDialog(
  action: Action,
  onClose: () => void
) {
  const entity = useEntity()
  const notices = useCertificateNotices()
  const notify = useNotify()
  const notifyError = useNotifyError()
  const form = useForm<TransferCertificateForm>({ quantity: "" })

  const emission = useMutation(createAction, {
    invalidates: [QUERY_KEY],
    onSuccess: (res) => {
      const created = res.data
      if (created) {
        notify(notices.sent(created.id, created.carbure_id), {
          variant: "success",
        })
      }
      onClose()
    },
    onError: (err) => notifyError(err),
  })

  const transfer = (value: TransferCertificateForm | undefined) => {
    if (!value?.holder || !value.quantity) return

    return emission.execute(entity.id, action.industry, {
      type: ActionType.TRANSFER,
      status: ActionStatus.PENDING,
      holder: value.holder.id,
      parent: action.id,
      quantity: value.quantity,
    })
  }

  return {
    form,
    transfer,
    loading: emission.loading,
    setMaxQuantity: () => form.setField("quantity", action.quantity_available),
  }
}
