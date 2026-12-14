import { useTranslation } from "react-i18next"

import { useForm } from "common/components/form2"
import { Confirm } from "common/components/dialog2"
import { useNotify, useNotifyError } from "common/components/notifications"
import { usePortal } from "common/components/portal"
import { useMutation } from "common/hooks/async"
import useEntity from "common/hooks/entity"
import { createAction } from "traceability/api"
import { QUERY_KEY } from "traceability/components/actions-page"
import { Action, ActionStatus, ActionType } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

export type RetireCertificateForm = {
  quantity?: string
}

export function energyQuantity(
  quantity: string | undefined,
  lhv: string | null | undefined
) {
  const quantityValue = Number(quantity)
  const lhvValue = Number(lhv)
  if (
    !quantity ||
    lhv == null ||
    lhv === "" ||
    !Number.isFinite(quantityValue) ||
    !Number.isFinite(lhvValue)
  ) {
    return ""
  }
  return (quantityValue * lhvValue).toFixed(3)
}

export function useRetireCertificateDialog(
  action: Action,
  onClose: () => void
) {
  const { t } = useTranslation()
  const entity = useEntity()
  const notify = useNotify()
  const notifyError = useNotifyError()
  const portal = usePortal()
  const form = useForm<RetireCertificateForm>({ quantity: "" })
  const year = new Date().getFullYear()

  const emission = useMutation(createAction, {
    invalidates: [QUERY_KEY],
    onSuccess: () => {
      notify(t("Le certificat de consommation a bien été émis."), {
        variant: "success",
      })
      onClose()
    },
    onError: (err) => notifyError(err),
  })

  const retire = (quantity: string) =>
    emission.execute(entity.id, action.industry, {
      type: ActionType.RETIRE,
      status: ActionStatus.ACCEPTED,
      holder: entity.id,
      parent: action.id,
      quantity,
    })

  const askConfirmation = (value: RetireCertificateForm | undefined) => {
    if (!value?.quantity) return
    const quantity = value.quantity
    const unit = action.inherited_fields.previous_material?.unit

    portal((close) => (
      <Confirm
        title={t("Confirmer la consommation")}
        description={t(
          "Voulez-vous consommer {{quantity}} au titre de {{year}} ?",
          {
            quantity: unit ? formatUnitActionDecimal(quantity, unit) : quantity,
            year,
          }
        )}
        confirm={t("Émettre le certificat")}
        onConfirm={() => retire(quantity)}
        onClose={close}
      />
    ))
  }

  return {
    form,
    askConfirmation,
    loading: emission.loading,
    year,
    setMaxQuantity: () => form.setField("quantity", action.quantity_available),
  }
}
