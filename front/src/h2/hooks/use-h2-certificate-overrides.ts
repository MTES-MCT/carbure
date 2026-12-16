import { useTranslation } from "react-i18next"

import { CertificatesOverrides } from "traceability/certificates"

export function useH2CertificateOverrides(): CertificatesOverrides {
  const { t } = useTranslation()

  return {
    columns: { previous_material: { header: t("Nature d'H2") } },
    filters: { origin_material: { label: t("Nature d'H2") } },
    fields: { working_date: { label: t("Date de création") } },
  }
}
