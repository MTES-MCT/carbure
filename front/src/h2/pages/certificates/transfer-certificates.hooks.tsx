import { Badge } from "@codegouvfr/react-dsfr/Badge"
import { useTranslation } from "react-i18next"

import { Button } from "common/components/button2"
import { usePortal } from "common/components/portal"
import useEntity from "common/hooks/entity"
import { Unit } from "common/types"
import { compact } from "common/utils/collection"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateDialog } from "h2/pages/certificates/components/transfer-certificate-dialog"
import { ActionsPageProps } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFields } from "traceability/hooks/action-fields"
import { useActionFilters } from "traceability/hooks/use-action-filters"
import { ActionTab } from "traceability/hooks/use-action-tabs"
import {
  type Action,
  ActionIndustry,
  ActionQuery,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

type H2CertificatesPageConfig = Pick<
  ActionsPageProps,
  | "industry"
  | "listTitle"
  | "detailTitle"
  | "fixedQuery"
  | "tabs"
  | "filters"
  | "columns"
  | "fieldsets"
  | "renderQuantityTotal"
>

export function useH2TransferCertificatesPage(): {
  page: H2CertificatesPageConfig
} {
  const { t } = useTranslation()
  const { isHRS } = useEntity()
  const { canAccessAdmin, canValidateCertificates } = useH2Permissions()

  const filters = useActionFilters()
  const columns = useActionColumns()
  const fields = useActionFields()
  const portal = usePortal()

  // A station's stock is the valorized certificate. A liable's stock is an
  // accepted transfer that still has quantity left. Admins see the stations.
  const stockQuery: Partial<ActionQuery> =
    isHRS || canAccessAdmin
      ? { type: [ActionType.VALORIZE], status: [ActionStatus.CREATED] }
      : { type: [ActionType.TRANSFER], status: [ActionStatus.ACCEPTED] }

  const transfer = canValidateCertificates && {
    header: t("Actions"),
    cell: (action: Action) => (
      <Button
        captive
        title={t("Céder")}
        priority="secondary"
        iconId="ri-send-plane-line"
        size="small"
        onClick={() =>
          portal((close) => (
            <TransferCertificateDialog onClose={close} action={action} />
          ))
        }
      />
    ),
  }
  const availableStatus = {
    header: t("Statut"),
    cell: () => <Badge severity="success">{t("Disponible")}</Badge>,
  }
  const stockHolder = canAccessAdmin ? columns.holder : undefined

  const identity = [
    { ...columns.carbure_id, header: t("N˚ d'identifiant Carbure") },
  ]
  const details = [
    columns.previous_material,
    columns.period,
    columns.total_emissions,
  ]
  const cessionColumns = [
    ...details,
    columns.quantity,
    { ...columns.holder, header: t("Redevable") },
  ]

  const tabs: ActionTab[] = [
    {
      key: "available",
      label: t("Disponibles"),
      query: { ...stockQuery, quantity_available: true },
      emptyLabel: t("Aucun certificat disponible."),
      columns: compact([
        availableStatus,
        stockHolder,
        ...details,
        columns.quantity_available,
        transfer,
      ]),
    },
    {
      key: "pending",
      label: t("En attente"),
      query: { type: [ActionType.TRANSFER], status: [ActionStatus.PENDING] },
      emptyLabel: t("Aucune cession en attente."),
      columns: cessionColumns,
    },
    {
      key: "accepted",
      label: t("Acceptés"),
      query: { type: [ActionType.TRANSFER], status: [ActionStatus.ACCEPTED] },
      emptyLabel: t("Aucune cession acceptée."),
      columns: cessionColumns,
    },
    {
      key: "rejected",
      label: t("Refusés"),
      query: { type: [ActionType.TRANSFER], status: [ActionStatus.REJECTED] },
      emptyLabel: t("Aucune cession refusée."),
      columns: cessionColumns,
    },
    {
      key: "history",
      label: t("Historique"),
      query: { ...stockQuery, quantity_available: false },
      emptyLabel: t("Aucun certificat n'a encore été entièrement cédé."),
      columns: compact([stockHolder, ...details, columns.quantity_available]),
    },
  ]

  return {
    page: {
      industry: ActionIndustry.H2,
      listTitle: t("Certificats"),
      detailTitle: t("Certificat d'hydrogène n˚"),
      fixedQuery: {},
      tabs,
      filters: [
        filters.year,
        {
          ...filters.holder,
          label: canAccessAdmin ? t("Société") : t("Redevable"),
        },
        filters.period,
        filters.origin_material,
      ],
      columns: identity,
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
            { ...fields.quantity, label: t("Quantité") },
            { ...fields.working_date, label: t("Date de création") },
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
    },
  }
}
