import { useTranslation } from "react-i18next"

import { Alert } from "common/components/alert2"
import { Button } from "common/components/button2"
import { Dialog } from "common/components/dialog2"
import { Form } from "common/components/form2"
import { usePortal } from "common/components/portal"
import { formatUnitOnly } from "common/utils/formatters"
import { TiruertLiableAutocomplete } from "common/molecules/tiruert-liable-autocomplete"
import { ActionDecimalInput } from "traceability/components/action-decimal-input"
import { useTransferCertificateDialog } from "./transfer-certificate-dialog.hooks"
import { Action } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

const FORM_ID = "transfer-certificate-form"

export type TransferCertificateDialogProps = {
  action: Action
  onClose: () => void
  // Set by a page that can open the parent lot. Absent for a liable holder.
  lotPath?: string
}

function co2Quantity(
  quantity: string | undefined,
  emissions: string | null | undefined
) {
  const quantityValue = Number(quantity)
  const emissionsValue = Number(emissions)
  if (
    !quantity ||
    !Number.isFinite(quantityValue) ||
    !Number.isFinite(emissionsValue)
  ) {
    return ""
  }
  return (quantityValue * emissionsValue).toFixed(3)
}

export const TransferCertificateDialog = ({
  action,
  onClose,
  lotPath,
}: TransferCertificateDialogProps) => {
  const { t } = useTranslation()
  const dialog = useTransferCertificateDialog(action, onClose)
  const quantity = dialog.form.bind("quantity")
  const previousMaterial = action.inherited_fields.previous_material
  const unit = previousMaterial?.unit
  const parent = action.parent

  return (
    <Dialog
      onClose={onClose}
      header={<Dialog.Title>{t("Certificat de cession")}</Dialog.Title>}
      footer={
        <Button
          type="submit"
          priority="primary"
          loading={dialog.loading}
          nativeButtonProps={{ form: FORM_ID }}
        >
          {t("Émettre un certificat de cession")}
        </Button>
      }
      size="medium"
    >
      <Form id={FORM_ID} form={dialog.form} onSubmit={dialog.transfer}>
        {parent && lotPath && (
          <Button
            customPriority="link"
            linkProps={{ to: lotPath, target: "_blank" }}
          >
            {t("Certificat lié au lot n°{{id}}", { id: parent.id })}
          </Button>
        )}

        {previousMaterial && (
          <Alert
            small
            severity="info"
            description={t(
              "Vous transmettez un certificat pour une quantité de type : {{name}}",
              { name: previousMaterial.name }
            )}
          />
        )}

        <ActionDecimalInput
          {...quantity}
          required
          min={0.001}
          max={action.quantity_available}
          label={t("Quantité d'énergie")}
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
          label={t("Quantité de CO2")}
          hintText={t("En {{unit}}", { unit: "g" })}
          value={co2Quantity(
            dialog.form.value.quantity,
            action.total_emissions?.total
          )}
          disabled
        />
        <TiruertLiableAutocomplete
          label={t("Redevable")}
          required
          {...dialog.form.bind("holder")}
        />
      </Form>
    </Dialog>
  )
}

export function TransferCertificateButton({
  action,
  lotPath,
}: {
  action: Action
  lotPath?: string
}) {
  const { t } = useTranslation()
  const portal = usePortal()

  return (
    <Button
      captive
      title={t("Céder")}
      priority="secondary"
      iconId="ri-send-plane-line"
      size="small"
      onClick={() =>
        portal((close) => (
          <TransferCertificateDialog
            action={action}
            onClose={close}
            lotPath={lotPath}
          />
        ))
      }
    />
  )
}
