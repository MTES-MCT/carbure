import { useMemo } from "react"
import { ActionQuery } from "traceability/types"

// The query builder sends `status` as `undefined` until a filter is chosen, and
// as `[]` once that filter is cleared. Neither must erase a value already set
// by the page or the tab. A non-empty value still replaces it.
function withoutCleared<T extends Partial<ActionQuery>>(query: T): T {
  const defined: T = { ...query }
  for (const key in defined) {
    const value = defined[key]
    if (value === undefined || (Array.isArray(value) && value.length === 0)) {
      delete defined[key]
    }
  }
  return defined
}

// Later queries override earlier ones. A cleared filter is omitted, so an
// earlier value stays.
type MergedQueries<T extends readonly Partial<ActionQuery>[]> =
  T extends readonly [infer Head, ...infer Tail]
    ? Tail extends readonly [Partial<ActionQuery>, ...Partial<ActionQuery>[]]
      ? Omit<Head, keyof MergedQueries<Tail>> & MergedQueries<Tail>
      : Head
    : Partial<ActionQuery>

export function useCombinedQuery<T extends Partial<ActionQuery>[]>(
  ...queries: T
): MergedQueries<T> {
  return useMemo(
    () =>
      queries.reduce<Partial<ActionQuery>>(
        (combined, query) => ({ ...combined, ...withoutCleared(query) }),
        {}
      ),
    // The rest array is new every render; React compares each query object.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    queries
  ) as MergedQueries<T>
}
