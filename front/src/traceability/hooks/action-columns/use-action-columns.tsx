import { useTranslation } from "react-i18next"

import { Cell, Column } from "common/components/table2"
import {
  applyCatalogOverrides,
  CatalogOverrides,
} from "traceability/hooks/catalog-overrides"
import { EntityManager } from "common/hooks/entity"
import { formatDate, formatUnitOnly } from "common/utils/formatters"
import { ActionStatusBadge } from "traceability/components/action-status-badge"
import { Action } from "traceability/types"
import {
  ACTION_EMISSIONS_UNIT,
  formatActionDecimal,
  formatUnitActionDecimal,
} from "traceability/utils/formatters"
import i18next from "i18next"

export type ActionColumn = Column<Action> & {
  condition?: (entity: EntityManager) => boolean
}

function renderHolder(holder: Action["holder"] | null | undefined) {
  return <Cell text={holder?.name ?? "-"} sub={holder?.entity_type} />
}

function renderMaterial(material: Action["material"] | undefined) {
  return (
    <Cell
      text={
        material &&
        i18next.t(material.code, {
          ns: "materials",
          defaultValue: material.name,
        })
      }
    />
  )
}

function useActionColumnCatalog() {
  const { t } = useTranslation()

  return {
    status: {
      key: "status",
      header: t("Statut"),
      cell: (action) => <ActionStatusBadge status={action.status} />,
    },

    sender: {
      header: t("Émetteur"),
      cell: (action) => renderHolder(action.parent?.holder),
    },

    recipient: {
      key: "holder",
      header: t("Destinataire"),
      cell: (action) => renderHolder(action.holder),
    },

    holder: {
      key: "holder",
      header: t("Société"),
      cell: (action) => renderHolder(action.holder),
    },

    material: {
      key: "material",
      header: t("Matière"),
      cell: (action) => renderMaterial(action.material),
    },

    origin_material: {
      key: "origin_material",
      header: t("Matière"),
      cell: (action) =>
        renderMaterial(action.inherited_fields?.origin_material),
    },

    previous_material: {
      key: "previous_material",
      header: t("Dernière matière déclarée"),
      cell: (action) =>
        renderMaterial(action.inherited_fields?.previous_material),
    },

    certificate: {
      key: "certificate",
      header: t("N° de certificat"),
      cell: (action) => (
        <Cell text={action.certificate?.certificate_id ?? ""} />
      ),
    },

    quantity: {
      key: "quantity",
      header: t("Quantité"),
      cell: (action) => {
        const text = formatActionDecimal(action.quantity)
        const unit =
          action.material?.unit ??
          action.inherited_fields?.previous_material?.unit

        return (
          <Cell
            text={text || "-"}
            sub={text && unit ? formatUnitOnly(unit) : undefined}
          />
        )
      },
    },

    quantity_available: {
      header: t("Quantité restante"),
      cell: (action) => {
        const quantityAvailable = formatActionDecimal(action.quantity_available)
        const unit =
          action.material?.unit ??
          action.inherited_fields?.previous_material?.unit

        return (
          <Cell
            text={quantityAvailable || "-"}
            sub={
              action.quantity && unit
                ? "/ " + formatUnitActionDecimal(action.quantity, unit)
                : undefined
            }
          />
        )
      },
    },

    shipping_distance: {
      key: "shipping_distance",
      header: t("Distance de transport"),
      cell: (action) => (
        <Cell
          text={action.shipping_distance?.toString() ?? "-"}
          sub={action.shipping_distance != null ? "km" : undefined}
        />
      ),
    },

    working_date: {
      key: "working_date",
      header: t("Date de référence"),
      cell: (action) => <Cell text={formatDate(action.working_date)} />,
    },

    site: {
      key: "site",
      header: t("Site"),
      cell: (action) => <Cell text={action.site?.name} />,
    },

    pos_id: {
      key: "pos_id",
      header: t("N° de POS"),
      cell: (action) => <Cell text={action.pos_id} />,
    },

    carbure_id: {
      key: "carbure_id",
      header: t("N° d'identifiant Carbure"),
      cell: (action) => <Cell text={action.carbure_id} />,
    },

    period: {
      key: "working_date",
      header: t("Période"),
      cell: (action) => (
        <Cell text={formatDate(action.working_date, "MM/yyyy")} />
      ),
    },

    total_emissions: {
      key: "total_emissions",
      header: t("Emissions"),
      cell: (action) => (
        <Cell
          text={formatActionDecimal(action.total_emissions?.total)}
          sub={ACTION_EMISSIONS_UNIT}
        />
      ),
    },
  } satisfies Record<string, ActionColumn>
}

export type ActionColumns = ReturnType<typeof useActionColumnCatalog>

export function useActionColumns(
  overrides?: CatalogOverrides<ActionColumns, ActionColumn>
) {
  return applyCatalogOverrides(useActionColumnCatalog(), overrides)
}
