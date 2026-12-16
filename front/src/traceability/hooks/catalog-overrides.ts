import { mergeDeepRight } from "ramda"

export type CatalogOverrides<Catalog> = {
  [Key in keyof Catalog]?: Partial<Catalog[Key]>
}

export function applyCatalogOverrides<Catalog extends object>(
  catalog: Catalog,
  overrides?: CatalogOverrides<Catalog>
): Catalog {
  if (!overrides) return catalog
  return mergeDeepRight(catalog, overrides) as unknown as Catalog
}
