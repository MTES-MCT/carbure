import { useTranslation } from "react-i18next"

import {
  ActionsPage,
  ActionsPageProps,
} from "traceability/components/actions-page"
import { ActionFieldset } from "traceability/hooks/action-fields"
import { ActionFilterDisplay } from "traceability/hooks/use-action-filters"

import { useCertificatesPage } from "./use-certificates-page"

type CertificatesPageDefault = "listTitle" | "detailTitle"

export type CertificatesPageProps = Omit<
  ActionsPageProps,
  CertificatesPageDefault | "filters" | "fieldsets"
> &
  Partial<Pick<ActionsPageProps, CertificatesPageDefault>> & {
    filters: ActionFilterDisplay[]
    fieldsets: ActionFieldset[]
  }

export function CertificatesPage({
  listTitle,
  detailTitle,
  tabs,
  filters,
  fieldsets,
  ...pageProps
}: CertificatesPageProps) {
  const { t } = useTranslation()
  const { tabs: defaultTabs } = useCertificatesPage()

  return (
    <ActionsPage
      {...pageProps}
      listTitle={listTitle ?? t("Certificats disponibles")}
      detailTitle={detailTitle ?? t("Certificat n˚")}
      tabs={tabs ?? defaultTabs}
      filters={filters}
      fieldsets={fieldsets}
    />
  )
}
