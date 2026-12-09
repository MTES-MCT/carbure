import { Badge } from "@codegouvfr/react-dsfr/Badge"
import { useTranslation } from "react-i18next"

import { Button } from "common/components/button2"
import { usePortal } from "common/components/portal"
import { Unit } from "common/types"
import { useH2Permissions } from "h2/hooks/use-h2-permissions"
import { TransferCertificateDialog } from "h2/pages/certificates/components/transfer-certificate-dialog"
import { ActionsPageProps } from "traceability/components/actions-page"
import {
  ActionColumn,
  useActionColumns,
} from "traceability/hooks/action-columns"
import { useActionFields } from "traceability/hooks/action-fields"
import {
  ActionFilterDisplay,
  useActionFilters,
} from "traceability/hooks/use-action-filters"
import { ActionTab } from "traceability/hooks/use-action-tabs"
import {
  type Action,
  ActionIndustry,
  ActionQuery,
  ActionSide,
  ActionStatus,
  ActionType,
} from "traceability/types"
import { formatUnitActionDecimal } from "traceability/utils/formatters"

type CertificatePageConfig = Pick<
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

const STATION_STOCK: Partial<ActionQuery> = {
  type: [ActionType.VALORIZE],
  status: [ActionStatus.CREATED],
}

const PENDING_TRANSFER: Partial<ActionQuery> = {
  type: [ActionType.TRANSFER],
  status: [ActionStatus.PENDING],
}

// recipient: the caller holds the row. sender: the caller holds the parent, not the row.
const RECEIVED_TRANSFER: Partial<ActionQuery> = {
  ...PENDING_TRANSFER,
  side: ActionSide.recipient,
}
const SENT_TRANSFER: Partial<ActionQuery> = {
  ...PENDING_TRANSFER,
  side: ActionSide.sender,
}

// Columns, filters, stock queries and tabs. Each page assembles its own config.
export function useCertificates() {
  const { t } = useTranslation()
  const actionColumns = useActionColumns()
  const actionFilters = useActionFilters()
  const fields = useActionFields()
  const portal = usePortal()
  const { canValidateCertificates } = useH2Permissions()

  const details = [
    { ...actionColumns.previous_material, header: t("Nature d'H2") },
    actionColumns.period,
    actionColumns.total_emissions,
  ]

  const columns = {
    carbureId: actionColumns.carbure_id,
    availableStatus: {
      header: t("Statut"),
      cell: () => <Badge severity="success">{t("Disponible")}</Badge>,
    } satisfies ActionColumn,
    status: actionColumns.status,
    details,
    quantity: actionColumns.quantity,
    quantityAvailable: actionColumns.quantity_available,
    holder: actionColumns.holder,
    liableHolder: { ...actionColumns.holder, header: t("Redevable") },
    sender: actionColumns.sender,
    transfer: canValidateCertificates
      ? {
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
      : undefined,
  }

  const filters = {
    year: actionFilters.year,
    period: actionFilters.period,
    originMaterial: {
      ...actionFilters.origin_material,
      label: t("Nature d'H2"),
    },
    holder: actionFilters.holder,
    liableHolder: { ...actionFilters.holder, label: t("Redevable") },
    sender: actionFilters.sender,
  }

  const tabs = {
    available(
      query: Partial<ActionQuery>,
      tabColumns: ActionColumn[]
    ): ActionTab {
      return {
        key: "available",
        label: t("Disponibles"),
        query: { ...query, quantity_available: true },
        emptyLabel: t("Aucun certificat disponible."),
        columns: tabColumns,
      }
    },
    pending(tabColumns: ActionColumn[]): ActionTab {
      return {
        key: "pending",
        label: t("En attente"),
        query: PENDING_TRANSFER,
        emptyLabel: t("Aucune cession en attente."),
        columns: tabColumns,
      }
    },
    received(tabColumns: ActionColumn[]): ActionTab {
      return {
        key: "received",
        label: t("Reçus"),
        query: RECEIVED_TRANSFER,
        emptyLabel: t("Aucune cession reçue."),
        columns: tabColumns,
      }
    },
    sent(tabColumns: ActionColumn[]): ActionTab {
      return {
        key: "sent",
        label: t("Envoyés"),
        query: SENT_TRANSFER,
        emptyLabel: t("Aucune cession envoyée."),
        columns: tabColumns,
      }
    },
    accepted(tabColumns: ActionColumn[]): ActionTab {
      return {
        key: "accepted",
        label: t("Acceptés"),
        query: {
          type: [ActionType.TRANSFER],
          status: [ActionStatus.ACCEPTED],
        },
        emptyLabel: t("Aucune cession acceptée."),
        columns: tabColumns,
      }
    },
    rejected(tabColumns: ActionColumn[]): ActionTab {
      return {
        key: "rejected",
        label: t("Refusés"),
        query: {
          type: [ActionType.TRANSFER],
          status: [ActionStatus.REJECTED],
        },
        emptyLabel: t("Aucune cession refusée."),
        columns: tabColumns,
      }
    },
    consumed(tabColumns: ActionColumn[]): ActionTab {
      return {
        key: "consumed",
        label: t("Consommés"),
        query: { type: [ActionType.CONSUME] },
        emptyLabel: t("Aucune consommation."),
        columns: tabColumns,
      }
    },
    history(
      query: Partial<ActionQuery>,
      tabColumns: ActionColumn[]
    ): ActionTab {
      return {
        key: "history",
        label: t("Historique"),
        query: { ...query, quantity_available: false },
        emptyLabel: t("Aucun certificat n'a encore été entièrement cédé."),
        columns: tabColumns,
      }
    },
  }

  function page({
    listTitle,
    filters: pageFilters,
    tabs: pageTabs,
    columns: pageColumns = [],
  }: {
    listTitle: string
    filters: ActionFilterDisplay[]
    tabs: ActionTab[]
    columns?: ActionColumn[]
  }): CertificatePageConfig {
    return {
      industry: ActionIndustry.H2,
      listTitle,
      detailTitle: t("Certificat d'hydrogène n˚"),
      fixedQuery: {},
      columns: pageColumns,
      filters: pageFilters,
      tabs: pageTabs,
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
    }
  }

  return { columns, filters, stationStock: STATION_STOCK, tabs, page }
}
