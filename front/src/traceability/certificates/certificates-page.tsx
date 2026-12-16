import { useTranslation } from "react-i18next"

import {
  ActionsPage,
  ActionsPageProps,
} from "traceability/components/actions-page"

import {
  CertificatesOverrides,
  useCertificatesPage,
} from "./use-certificates-page"

type CertificatesPageDefault = "listTitle" | "detailTitle" | "filters"

export type CertificatesPageProps = Omit<
  ActionsPageProps,
  CertificatesPageDefault | "columns"
> &
  Partial<Pick<ActionsPageProps, CertificatesPageDefault>> & {
    overrides?: CertificatesOverrides
  }

export function CertificatesPage({
  listTitle,
  detailTitle,
  tabs,
  filters,
  fieldsets,
  overrides,
  ...pageProps
}: CertificatesPageProps) {
  const { t } = useTranslation()
  const defaults = useCertificatesPage(overrides)

  return (
    <ActionsPage
      {...pageProps}
      listTitle={listTitle ?? t("Certificats")}
      detailTitle={detailTitle ?? t("Certificat n˚")}
      tabs={tabs ?? [defaults.tabs.available, defaults.tabs.history]}
      // Each tab carries its columns. An empty list keeps them from being repeated.
      columns={[]}
      filters={filters ?? defaults.defaultFilters}
      fieldsets={fieldsets ?? defaults.fieldsets}
    />
  )
}
