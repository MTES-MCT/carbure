import { QueryBuilder } from "common/hooks/query-builder-2"
import { apiTypes, QueryParams } from "common/services/api-fetch.types"
import {
  PathsApiEntitiesAdminUsersFiltersGetParametersQueryFilter as AdminUserQueryFilter,
  PathsApiEntitiesAdminUsersGetParametersQueryEntity_type as AdminUserQueryEntityType,
  PathsApiEntitiesAdminUsersGetParametersQueryOrder_by as AdminUserOrder,
  PathsApiEntitiesAdminUsersGetParametersQueryRole as AdminUserQueryRole,
} from "api-schema"

export type EntityDetails = apiTypes["EntityMetrics"]

export type AdminUserQueryBuilder = QueryBuilder<undefined, AdminUserOrder[]>
export type AdminUserQuery = AdminUserQueryBuilder["query"] & {
  [AdminUserQueryFilter.entity_type]?: AdminUserQueryEntityType[]
  [AdminUserQueryFilter.role]?: AdminUserQueryRole[]
  [AdminUserQueryFilter.is_active]?: QueryParams<"/entities/admin-users/">["is_active"]
}

export { AdminUserQueryFilter }
