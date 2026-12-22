import { useTranslation } from "react-i18next"

import { Normalizer } from "common/utils/normalize"
import {
  applyCatalogOverrides,
  CatalogOverrides,
} from "traceability/hooks/catalog-overrides"
import { EntityManager } from "common/hooks/entity"
import { ActionFilter, ActionStatus } from "traceability/types"
import { getActionStatusLabel } from "traceability/utils/formatters"
import { normalizeMaterialFilter } from "traceability/normalizers"

export type ActionFilterDisplay = {
  key: ActionFilter
  label: string
  normalizer?: Normalizer<string, string>
  condition?: (entity: EntityManager) => boolean
}

function useActionFilterCatalog() {
  const { t } = useTranslation()

  const filters = {
    sender: {
      key: ActionFilter.sender,
      label: t("Émetteur"),
    },

    recipient: {
      key: ActionFilter.recipient,
      label: t("Destinataire"),
    },

    category: {
      key: ActionFilter.category,
      label: t("Catégorie"),
    },

    material: {
      key: ActionFilter.material,
      label: t("Matière"),
      normalizer: normalizeMaterialFilter,
    },

    origin_material: {
      key: ActionFilter.origin_material,
      label: t("Matière d'origine"),
      normalizer: normalizeMaterialFilter,
    },

    order_by: {
      key: ActionFilter.order_by,
      label: t("Tri"),
    },

    shipping_method: {
      key: ActionFilter.shipping_method,
      label: t("Mode de transport"),
    },

    site: {
      key: ActionFilter.site,
      label: t("Site"),
    },

    status: {
      key: ActionFilter.status,
      label: t("Statut"),
      normalizer: (status) => {
        return {
          value: status,
          label: getActionStatusLabel(status as ActionStatus),
        }
      },
    },

    type: {
      key: ActionFilter.type,
      label: t("Type"),
    },

    year: {
      key: ActionFilter.year,
      label: t("Année"),
      normalizer: (year) => ({
        value: String(year),
        label: String(year),
      }),
    },

    period: {
      key: ActionFilter.period,
      label: t("Période"),
    },
  } satisfies Record<ActionFilter, ActionFilterDisplay>

  return {
    ...filters,
    holder: {
      ...filters.recipient,
      label: t("Société"),
    },
  }
}

export type ActionFilters = ReturnType<typeof useActionFilterCatalog>

export function useActionFilters(
  overrides?: CatalogOverrides<ActionFilters, ActionFilterDisplay>
) {
  return applyCatalogOverrides(useActionFilterCatalog(), overrides)
}
