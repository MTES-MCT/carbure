import {
  PathsApiTraceabilityActionsGetParametersQueryOrder_by as ActionOrderBy,
  PathsApiTraceabilityActionsGetParametersQuerySide as ActionSide,
  PathsApiTraceabilityActionsGetParametersQueryStatus as ActionStatus,
  PathsApiTraceabilityActionsFiltersGetParametersQueryFilter as ActionFilter,
  PathsApiTraceabilityActionsGetParametersQueryShipping_method as ActionShippingMethod,
  PathsApiTraceabilityActionsGetParametersQueryType as ActionType,
} from "api-schema"
export { PathsApiTraceabilityActionsGetParametersQueryIndustry as ActionIndustry } from "api-schema"
import { QueryBuilder } from "common/hooks/query-builder-2"
import { apiTypes } from "common/services/api-fetch.types"

export type Action = apiTypes["ActionSchema"]
export type ActionCreateRequest = apiTypes["ActionCreateRequestRequest"]
export type InheritedFieldKey = keyof Action["inherited_fields"]
export type ActionTotalEmissions = NonNullable<Action["total_emissions"]>
export type ActionEmissionField = Exclude<keyof ActionTotalEmissions, "total">
export type ActionHolder = NonNullable<Action["holder"]>
export type ActionMaterial = NonNullable<Action["material"]>
export type ActionSite = NonNullable<Action["site"]>
export type ActionCertificate = NonNullable<Action["certificate"]>

export type ActionQueryBuilder = QueryBuilder<ActionStatus[], ActionOrderBy[]>

export type ActionQuery = Omit<ActionQueryBuilder["query"], "year"> & {
  // Several years, like the other filters. Absent means every year.
  year?: string[]
  quantity_available?: boolean
  side?: ActionSide
  [ActionFilter.sender]?: string[]
  [ActionFilter.recipient]?: string[]
  [ActionFilter.type]?: ActionType[]
  [ActionFilter.material]?: string[]
  [ActionFilter.category]?: string[]
  [ActionFilter.origin_material]?: string[]
  [ActionFilter.shipping_method]?: ActionShippingMethod[]
  [ActionFilter.site]?: string[]
}

export {
  ActionType,
  ActionStatus,
  ActionSide,
  ActionShippingMethod,
  ActionFilter,
  ActionOrderBy,
}
