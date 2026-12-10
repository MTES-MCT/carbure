import { api } from "common/services/api-fetch"
import { download } from "common/services/api"
import { ActionCombination } from "traceability/hooks/action-combinations"
import {
  ActionCreateRequest,
  ActionFilter,
  ActionIndustry,
  ActionQuery,
} from "traceability/types"

export function getActionFilters(
  filter: ActionFilter,
  industry: ActionIndustry,
  query: ActionQuery
) {
  return api
    .GET("/traceability/actions/filters/", {
      params: {
        query: { ...query, filter, industry },
      },
    })
    .then((res) => res.data ?? [])
}

export function getActions(
  industry: ActionIndustry,
  query: ActionQuery,
  combinations?: ActionCombination[]
) {
  return api.GET("/traceability/actions/", {
    params: {
      query: {
        ...query,
        industry,
        ...(combinations ? { combinations: JSON.stringify(combinations) } : {}),
      },
    },
  })
}

export function getActionCounts(
  industry: ActionIndustry,
  entityId: number,
  combinations: ActionCombination[],
  query: Partial<ActionQuery> = {}
) {
  return api.GET("/traceability/actions/counts/", {
    params: {
      query: {
        ...query,
        entity_id: entityId,
        industry,
        combinations: JSON.stringify(combinations),
      },
    },
  })
}

export function createAction(
  entity_id: number,
  industry: ActionIndustry,
  action: ActionCreateRequest
) {
  return api.POST("/traceability/actions/", {
    params: {
      query: { entity_id, industry },
    },
    body: action,
  })
}

export function deleteAction(
  entity_id: number,
  id: number,
  industry: ActionIndustry
) {
  return api.DELETE("/traceability/actions/{id}/", {
    params: {
      path: { id },
      query: { entity_id, industry },
    },
  })
}

export function getActionDetail(
  entity_id: number,
  id: number,
  industry: ActionIndustry
) {
  return api.GET("/traceability/actions/{id}/", {
    params: {
      path: { id },
      query: { entity_id, industry },
    },
  })
}

export function downloadActionImportTemplate(
  entity_id: number,
  industry: ActionIndustry
) {
  return download("/traceability/actions/import/template/", {
    entity_id,
    industry,
  })
}

export function importActionsFromExcel(
  entity_id: number,
  industry: ActionIndustry,
  file: File
) {
  return api.POST("/traceability/actions/import/", {
    params: {
      query: { entity_id, industry },
    },
    body: { file },
  })
}
