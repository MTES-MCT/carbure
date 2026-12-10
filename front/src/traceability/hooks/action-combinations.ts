import { ActionQuery } from "traceability/types"

// Pagination and scope stay on the request. A combination is only the filters.
const REQUEST_FIELDS = [
  "entity_id",
  "page",
  "page_size",
  "limit",
  "order_by",
  "search",
]

export type ActionCombination = Omit<
  Partial<ActionQuery>,
  (typeof REQUEST_FIELDS)[number]
>

// Later queries override earlier ones. An undefined value does not erase a previous one.
type QueryInput = Partial<ActionQuery> & { page_size?: number; limit?: number }

export function actionCombination(
  ...queries: Array<QueryInput | undefined>
): ActionCombination {
  const combination: Record<string, unknown> = {}

  for (const query of queries) {
    if (!query) continue
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || REQUEST_FIELDS.includes(key)) continue
      combination[key] = value
    }
  }

  return combination
}
