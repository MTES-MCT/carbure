import { useTranslation } from "react-i18next"

import {
  AcceptActionButton,
  RejectActionButton,
  StatusTexts,
  StatusVariantProps,
} from "traceability/components/action-status-button"

export type CertificateStatusButtonProps = Partial<StatusTexts> &
  Omit<StatusVariantProps, keyof StatusTexts>

export function AcceptCertificateButton({
  label,
  confirmTitle,
  confirmDescription,
  successMessage,
  ...props
}: CertificateStatusButtonProps) {
  const { t } = useTranslation()

  return (
    <AcceptActionButton
      {...props}
      label={label ?? t("Accepter")}
      confirmTitle={confirmTitle ?? t("Accepter le certificat")}
      confirmDescription={
        confirmDescription ?? t("Voulez-vous accepter ce certificat ?")
      }
      successMessage={successMessage ?? t("Le certificat a bien été accepté.")}
    />
  )
}

export function RejectCertificateButton({
  label,
  confirmTitle,
  confirmDescription,
  successMessage,
  ...props
}: CertificateStatusButtonProps) {
  const { t } = useTranslation()

  return (
    <RejectActionButton
      {...props}
      label={label ?? t("Refuser")}
      confirmTitle={confirmTitle ?? t("Refuser le certificat")}
      confirmDescription={
        confirmDescription ?? t("Voulez-vous refuser ce certificat ?")
      }
      successMessage={successMessage ?? t("Le certificat a bien été refusé.")}
    />
  )
}

export function useCertificateStatusButtons() {
  return {
    AcceptCertificateButton,
    RejectCertificateButton,
  }
}
