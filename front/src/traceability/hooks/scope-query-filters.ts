import { ActionQuery } from "traceability/types"

// Choices stay inside the values a page or a tab already set. A key the query
// does not constrain keeps every choice.
export function optionsWithinQuery<T>(
  options: T[],
  query: Partial<ActionQuery>,
  key: string
) {
  const value = (query as Record<string, unknown>)[key]
  if (!Array.isArray(value) || value.length === 0) return options
  const allowed = new Set(value.map(String))
  return options.filter((option) => allowed.has(String(option)))
}
