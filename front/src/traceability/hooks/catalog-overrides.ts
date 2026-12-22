import { mergeDeepRight } from "ramda"

export type CatalogOverrides<Catalog, Item = Catalog[keyof Catalog]> = {
  [Key in keyof Catalog]?: Partial<Item>
}

export function applyCatalogOverrides<Catalog extends object, Item>(
  catalog: Catalog,
  overrides?: CatalogOverrides<Catalog, Item>
): Catalog {
  if (!overrides) return catalog
  return mergeDeepRight(catalog, overrides) as unknown as Catalog
}
