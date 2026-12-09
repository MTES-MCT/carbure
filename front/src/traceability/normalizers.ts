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

export const normalizeActionSite: Normalizer<ActionSite> = (site) => ({
  label: site.name,
  value: site,
})
