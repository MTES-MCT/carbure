import { Badge } from "@codegouvfr/react-dsfr/Badge"
import { useTranslation } from "react-i18next"

import { Unit } from "common/types"
import { TransferCertificateButton } from "h2/components/transfer-certificate-dialog"
import { ActionsPageProps } from "traceability/components/actions-page"
import {
  ActionColumn,
  useActionColumns,
} from "traceability/hooks/action-columns"
import { useActionFields } from "traceability/hooks/action-fields"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionIndustry } from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

export function useCertificateOverrides() {
  const { t } = useTranslation()
  const actionColumns = useActionColumns()
  const actionFilters = useActionFilters()
  const fields = useActionFields()

  const columns = {
    ...actionColumns,
    previous_material: {
      ...actionColumns.previous_material,
      header: t("Nature d'H2"),
    },
    liableHolder: {
      ...actionColumns.holder,
      header: t("Redevable"),
    },
    availableStatus: {
      header: t("Statut"),
      cell: () => <Badge severity="success">{t("Disponible")}</Badge>,
    } satisfies ActionColumn,
    emptiedStatus: {
      header: t("Statut"),
      cell: () => <Badge>{t("Vidé")}</Badge>,
    } satisfies ActionColumn,
    transfer: {
      header: t("Actions"),
      cell: (action) => <TransferCertificateButton action={action} />,
    } satisfies ActionColumn,
  }

  const filters = {
    ...actionFilters,
    origin_material: {
      ...actionFilters.origin_material,
      label: t("Nature d'H2"),
    },
    liableHolder: {
      ...actionFilters.holder,
      label: t("Redevable"),
    },
  }

  const pageProps: Pick<
    ActionsPageProps,
    | "industry"
    | "detailTitle"
    | "fixedQuery"
    | "columns"
    | "filters"
    | "fieldsets"
    | "renderQuantityTotal"
  > = {
    industry: ActionIndustry.H2,
    detailTitle: t("Certificat d'hydrogène n˚"),
    fixedQuery: {},
    // Columns and filters live on each tab. These stay empty so they are not prepended.
    columns: [],
    filters: [],
    renderQuantityTotal: (count, total) =>
      t("{{count}} certificats pour un total de {{total}}", {
        count,
        total: formatUnitActionDecimal(total ?? 0, Unit.kg),
      }),
    fieldsets: [
      {
        legend: t("Certificat"),
        fields: [
          fields.carbure_id,
          { ...fields.holder, label: t("Société") },
          { ...fields.previous_material, label: t("Nature d'H2") },
          { ...fields.working_date, label: t("Date de création") },
          { ...fields.quantity, label: t("Quantité") },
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
  }

  return { columns, filters, pageProps }
}
