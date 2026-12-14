import { useMemo } from "react"

import { useQueryBuilder } from "common/hooks/query-builder-2"
import { ActionQuery, ActionQueryBuilder } from "traceability/types"

export function useActionQueryBuilder() {
  const {
    query: pageQuery,
    state,
    actions,
  } = useQueryBuilder<ActionQueryBuilder["config"]>()

  const query = useMemo((): ActionQuery => {
    // The query builder always sends a page year. On this list the year is a filter.
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const { year: pageYear, ...rest } = pageQuery

    const selectedYears = state.filters.year
    if (!selectedYears?.length) return rest
    return { ...rest, year: selectedYears }
  }, [pageQuery, state.filters.year])

  return { query, state, actions }
}
