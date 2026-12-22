import { Badge } from "@codegouvfr/react-dsfr/Badge"
import { useTranslation } from "react-i18next"

import type { CertificatesPageProps } from "./certificates-page"

import {
  ActionColumn,
  ActionColumns,
  useActionColumns,
} from "traceability/hooks/action-columns"
import {
  ActionField,
  ActionFields,
  useActionFields,
} from "traceability/hooks/action-fields"
import { CatalogOverrides } from "traceability/hooks/catalog-overrides"
import {
  ActionFilters,
  ActionFilterDisplay,
  useActionFilters,
} from "traceability/hooks/use-action-filters"

export type CertificatesOverrides = {
  columns?: CatalogOverrides<ActionColumns, ActionColumn>
  filters?: CatalogOverrides<ActionFilters, ActionFilterDisplay>
  fields?: CatalogOverrides<ActionFields, ActionField>
}

export function useCertificatesPage(
  overrides?: CertificatesOverrides
): Omit<CertificatesPageProps, "industry" | "fixedQuery"> {
  const { t } = useTranslation()

  const filters = useActionFilters(overrides?.filters)
  const fields = useActionFields(overrides?.fields)
  const columns = useActionColumns(overrides?.columns)

  const statusColumns = {
    availableStatus: {
      header: t("Statut"),
      cell: () => <Badge severity="success">{t("Disponible")}</Badge>,
    } satisfies ActionColumn,

    emptiedStatus: {
      header: t("Statut"),
      cell: () => <Badge>{t("Vidé")}</Badge>,
    } satisfies ActionColumn,
  }

  return {
    filters: [
      filters.year,
      filters.period,
      filters.origin_material,
      filters.sender,
      filters.recipient,
    ],

    columns: [
      columns.sender,
      columns.recipient,
      columns.carbure_id,
      columns.previous_material,
      columns.period,
      columns.total_emissions,
      columns.quantity_available,
    ],

    fieldsets: [
      {
        legend: t("Certificat"),
        fields: [
          fields.carbure_id,
          fields.holder,
          fields.quantity,
          fields.working_date,
        ],
      },
      {
        legend: t("Émissions/réductions"),
        fields: [
          fields.ei,
          fields.ep,
          fields.etd,
          fields.eu,
          fields.eccs,
          fields.total_emissions,
        ],
      },
    ],

    tabs: [
      {
        key: "available",
        label: t("Disponibles"),
        query: { quantity_available: true },
        emptyLabel: t("Aucun certificat disponible."),
        leadingColumns: [statusColumns.availableStatus],
      },
      {
        key: "history",
        label: t("Historique"),
        query: { quantity_available: false },
        emptyLabel: t("Aucun certificat vidé."),
        leadingColumns: [statusColumns.emptiedStatus],
      },
    ],
  }
}
