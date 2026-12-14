import { useLocation } from "react-router"
import { useTranslation } from "react-i18next"

import { Button } from "common/components/button2"
import { Dialog } from "common/components/dialog2"
import { Form } from "common/components/form2"
import { TextInput } from "common/components/inputs2"
import { usePortal } from "common/components/portal"
import { formatUnitOnly } from "common/utils/formatters"
import { ActionDecimalInput } from "traceability/components/action-decimal-input"
import { Action } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"
import {
  energyQuantity,
  useRetireCertificateDialog,
} from "./retire-certificate-dialog.hooks"

const FORM_ID = "retire-certificate-form"

export const RetireCertificateDialog = ({
  action,
  onClose,
}: {
  action: Action
  onClose: () => void
}) => {
  const { t } = useTranslation()
  const location = useLocation()
  const dialog = useRetireCertificateDialog(action, onClose)
  const quantity = dialog.form.bind("quantity")
  const previousMaterial = action.inherited_fields.previous_material
  const unit = previousMaterial?.unit

  return (
    <Dialog
      onClose={onClose}
      header={
        <Dialog.Title>
          {t("Certificat de consommation d'hydrogène")}
        </Dialog.Title>
      }
      footer={
        <Button
          type="submit"
          priority="primary"
          loading={dialog.loading}
          nativeButtonProps={{ form: FORM_ID }}
        >
          {t("Émettre un certificat de consommation d'hydrogène")}
        </Button>
      }
      size="medium"
    >
      <Form id={FORM_ID} form={dialog.form} onSubmit={dialog.askConfirmation}>
        <Button
          customPriority="link"
          linkProps={{
            to: {
              pathname: location.pathname,
              search: location.search,
              hash: `action/${action.id}`,
            },
            target: "_blank",
          }}
        >
          {t("Volume d'origine n°{{id}}", {
            id: action.carbure_id ?? action.id,
          })}
        </Button>

        <TextInput
          label={t("Année")}
          value={String(dialog.year)}
          disabled
          readOnly
        />

        <ActionDecimalInput
          {...quantity}
          required
          min={0.001}
          max={action.quantity_available}
          label={t("Quantité d'hydrogène")}
          hintText={
            unit ? t("En {{unit}}", { unit: formatUnitOnly(unit) }) : undefined
          }
          addon={
            <Button priority="primary" onClick={dialog.setMaxQuantity}>
              {t("Max")}
            </Button>
          }
          state={quantity.state ?? "info"}
          stateRelatedMessage={
            quantity.stateRelatedMessage ??
            t("{{available}} disponible au total", {
              available: unit
                ? formatUnitActionDecimal(action.quantity_available, unit)
                : action.quantity_available,
            })
          }
        />
        <ActionDecimalInput
          label={t("Quantité convertie")}
          hintText={t("En {{unit}}", { unit: "MJ" })}
          value={energyQuantity(
            dialog.form.value.quantity,
            previousMaterial?.lhv
          )}
          disabled
        />
      </Form>
    </Dialog>
  )
}

export function RetireCertificateButton({ action }: { action: Action }) {
  const { t } = useTranslation()
  const portal = usePortal()

  return (
    <Button
      captive
      title={t("Consommer")}
      priority="secondary"
      iconId="ri-arrow-down-circle-line"
      size="small"
      onClick={() =>
        portal((close) => (
          <RetireCertificateDialog action={action} onClose={close} />
        ))
      }
    />
  )
}
