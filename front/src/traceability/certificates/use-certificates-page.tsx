import { Badge } from "@codegouvfr/react-dsfr/Badge"
import { useTranslation } from "react-i18next"

import {
  ActionColumn,
  ActionColumns,
  useActionColumns,
} from "traceability/hooks/action-columns"
import { ActionFields, useActionFields } from "traceability/hooks/action-fields"
import { CatalogOverrides } from "traceability/hooks/catalog-overrides"
import { ActionTab } from "traceability/hooks/use-action-tabs"
import {
  ActionFilters,
  useActionFilters,
} from "traceability/hooks/use-action-filters"

export type CertificatesOverrides = {
  columns?: CatalogOverrides<ActionColumns>
  filters?: CatalogOverrides<ActionFilters>
  fields?: CatalogOverrides<ActionFields>
}

export function useCertificatesPage(overrides?: CertificatesOverrides) {
  const { t } = useTranslation()
  const actionColumns = useActionColumns(overrides?.columns)
  const filters = useActionFilters(overrides?.filters)
  const fields = useActionFields(overrides?.fields)

  const columns = {
    ...actionColumns,
    availableStatus: {
      header: t("Statut"),
      cell: () => <Badge severity="success">{t("Disponible")}</Badge>,
    } satisfies ActionColumn,
    emptiedStatus: {
      header: t("Statut"),
      cell: () => <Badge>{t("Vidé")}</Badge>,
    } satisfies ActionColumn,
  }

  const tabs = {
    available: {
      key: "available",
      label: t("Disponibles"),
      query: { quantity_available: true },
      emptyLabel: t("Aucun certificat disponible."),
    },
    history: {
      key: "history",
      label: t("Historique"),
      query: { quantity_available: false },
      emptyLabel: t("Aucun certificat vidé."),
    },
  } satisfies Record<string, ActionTab>

  return {
    columns,
    filters,
    fields,
    tabs,
  }
}
