import { useTranslation } from "react-i18next"

import { CertificatesOverrides } from "traceability/certificates"

export function useH2CertificateOverrides(): CertificatesOverrides {
  const { t } = useTranslation()

  return {
    columns: {
      previous_material: { header: t("Nature d'H2") },
      sender: { condition: (entity) => !entity.isHRS },
      recipient: { condition: (entity) => !entity.isHRS && !entity.isOperator },
    },
    filters: {
      origin_material: { label: t("Nature d'H2") },
      sender: { condition: (entity) => !entity.isHRS },
      recipient: { condition: (entity) => !entity.isHRS && !entity.isOperator },
    },
    fields: {
      working_date: { label: t("Date de création") },
    },
  }
}
