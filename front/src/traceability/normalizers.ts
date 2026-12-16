import i18next from "i18next"
import { Normalizer } from "common/utils/normalize"
import { ActionMaterial, ActionSite } from "traceability/types"

export const normalizeActionMaterial: Normalizer<ActionMaterial> = (
  material
) => ({
  label: i18next.t(material.code, {
    ns: "materials",
    defaultValue: material.name,
  }),
  value: material,
})

export const normalizeMaterialFilter: Normalizer<string> = (materialCode) => ({
  label: i18next.t(materialCode, {
    ns: "materials",
    defaultValue: materialCode,
  }),
  value: materialCode,
})

export const normalizeActionSite: Normalizer<ActionSite> = (site) => ({
  label: site.name,
  value: site,
})
