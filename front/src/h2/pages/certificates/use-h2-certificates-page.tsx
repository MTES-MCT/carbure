import { useTranslation } from "react-i18next"

import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { Unit } from "common/types"
import { useH2CertificateOverrides } from "h2/hooks/use-h2-certificate-overrides"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateButton } from "h2/pages/certificates/components/transfer-certificate-dialog"
import {
  CertificatesPageProps,
  useCertificatesPage,
} from "traceability/certificates"
import {
  Action,
  ActionIndustry,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

export function useH2CertificatesPage() {
  const { t } = useTranslation()
  const routes = useRoutes()
  const entity = useEntity()
  const { canTransferCertificates } = useH2Permissions()
  const certificates = useCertificatesPage(useH2CertificateOverrides())

  const transfer = (action: Action) => (
    <TransferCertificateButton
      action={action}
      lotPath={
        entity.isHRS && action.parent
          ? routes
              .HYDROGEN(new Date(action.parent.working_date).getFullYear())
              .LOT(action.parent.id)
          : undefined
      }
    />
  )

  const fixedQuery = entity.isHRS
    ? {
        type: [ActionType.VALORIZE],
        status: [ActionStatus.CREATED],
      }
    : {
        type: [ActionType.TRANSFER],
        status: [ActionStatus.ACCEPTED],
        side: ActionSide.recipient,
      }

  const dataColumns = [
    certificates.columns.carbure_id,
    certificates.columns.previous_material,
    certificates.columns.period,
    certificates.columns.total_emissions,
    certificates.columns.quantity_available,
  ]
  const partyColumns = entity.isHRS ? [] : [certificates.columns.sender]
  const columns = [...partyColumns, ...dataColumns]

  const baseFilters = [
    certificates.filters.year,
    certificates.filters.period,
    certificates.filters.origin_material,
  ]
  const partyFilters = entity.isHRS ? [] : [certificates.filters.sender]

  const tabs = {
    available: {
      ...certificates.tabs.available,
      columns: [certificates.columns.availableStatus, ...columns],
      commands: canTransferCertificates ? transfer : undefined,
    },
    history: {
      ...certificates.tabs.history,
      columns: [certificates.columns.emptiedStatus, ...columns],
    },
  }

  const page: CertificatesPageProps = {
    industry: ActionIndustry.H2,
    detailTitle: t("Certificat d'hydrogène n˚"),
    fixedQuery,
    filters: [...baseFilters, ...partyFilters],
    fieldsets: [
      {
        legend: t("Certificat"),
        fields: [
          certificates.fields.carbure_id,
          certificates.fields.holder,
          certificates.fields.quantity,
          certificates.fields.working_date,
        ],
      },
      {
        legend: t("Émissions/réductions"),
        fields: [
          certificates.fields.ei,
          certificates.fields.ep,
          certificates.fields.etd,
          certificates.fields.eu,
          certificates.fields.eccs,
          certificates.fields.total_emissions,
        ],
      },
    ],
    renderQuantityTotal: (count, total, available) =>
      t(
        "{{count}} certificats, {{available}} restants pour un total de {{total}}",
        {
          count,
          available: formatUnitActionDecimal(available ?? 0, Unit.kg),
          total: formatUnitActionDecimal(total ?? 0, Unit.kg),
        }
      ),
    tabs: [tabs.available, tabs.history],
  }

  return {
    page,
    columns: certificates.columns,
    dataColumns,
    filters: certificates.filters,
    baseFilters,
    tabs,
  }
}
