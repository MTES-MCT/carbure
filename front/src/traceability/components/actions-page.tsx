import { ReactNode, useCallback } from "react"
import { useLocation, useNavigate } from "react-router"
import { isEmpty } from "ramda"

import HashRoute from "common/components/hash-route"
import { ActionBar, Content, Main } from "common/components/scaffold"
import { Table } from "common/components/table2"
import { useQuery } from "common/hooks/async"
import useEntity from "common/hooks/entity"
import { usePrivateNavigation } from "common/layouts/navigation"
import { Tabs } from "common/components/tabs2"
import { FilterMultiSelect2 } from "common/molecules/filter-multiselect2"
import { RecapQuantity } from "common/molecules/recap-quantity"

import { getActionCounts, getActionFilters, getActions } from "traceability/api"
import { actionCombination } from "traceability/hooks/action-combinations"
import {
  Action,
  ActionFilter,
  ActionIndustry,
  ActionQuery,
} from "traceability/types"
import { useActionQueryBuilder } from "traceability/hooks/use-action-query-builder"
import { ActionFilterDisplay } from "traceability/hooks/use-action-filters"
import { ActionColumn } from "traceability/hooks/action-columns"
import { useCombinedQuery } from "traceability/hooks/use-combined-query"
import { useStableQuery } from "traceability/hooks/use-stable-query"
import { ActionTab, useActionTabs } from "traceability/hooks/use-action-tabs"
import { ActionModal } from "traceability/components/action-modal"
import { ActionExcelImportDialog } from "traceability/components/action-excel-import-dialog"
import { ActionFieldset } from "traceability/hooks/action-fields"
import { Button } from "common/components/button2"
import { FrIconClassName } from "@codegouvfr/react-dsfr"
import { SearchInput } from "common/components/inputs2"
import { Pagination } from "common/components/pagination2"

export const QUERY_KEY = "traceability-actions"
export const COUNTS_QUERY_KEY = "traceability-action-counts"

export type MainAction = {
  icon: FrIconClassName
  label: string
  onAction: () => void
}

export type ExcelImportConfig = {
  buttonLabel: string
  description: ReactNode

  // Temporary attribute to add labels to the fields of the excel import that are not stored on the Action model (ex: lot_id, batch_id, etc..)
  fieldLabels?: Record<string, string>
}

export type { ActionTab }

export type ActionsPageProps = {
  listTitle: string
  detailTitle: string
  fixedQuery: Partial<ActionQuery>
  tabs?: ActionTab[]
  mainAction?: MainAction
  renderDetailActions?: (action: Action) => ReactNode
  excelImport?: ExcelImportConfig
  filters: ActionFilterDisplay[]
  columns: ActionColumn[]
  fieldsets?: ActionFieldset[]
  industry: ActionIndustry
  emptyState?: ReactNode
  renderQuantityTotal?: (count: number, total?: string) => ReactNode
}

export const ActionsPage = ({
  listTitle,
  detailTitle,
  fixedQuery: _fixedQuery,
  tabs,
  mainAction,
  renderDetailActions,
  excelImport,
  filters,
  columns,
  fieldsets,
  industry,
  emptyState,
  renderQuantityTotal,
}: ActionsPageProps) => {
  usePrivateNavigation(listTitle)

  const entity = useEntity()
  const location = useLocation()
  const navigate = useNavigate()
  const actionTabs = useActionTabs(tabs)
  const fixedQuery = useStableQuery(_fixedQuery)

  const visibleColumns = columns.filter(
    (column) => column.condition?.(entity) ?? true
  )

  const visibleFilters = filters.filter(
    (filter) => filter.condition?.(entity) ?? true
  )

  const filterLabels = Object.fromEntries(
    visibleFilters.map((filter) => [filter.key, filter.label])
  ) as Partial<Record<ActionFilter, string>>

  const fieldLabels = {
    ...Object.fromEntries(
      (fieldsets ?? []).flatMap((fieldset) =>
        fieldset.fields.map((field) => [field.key, field.label])
      )
    ),
    ...excelImport?.fieldLabels,
  }

  const filterNormalizers = Object.fromEntries(
    visibleFilters
      .filter((filter) => filter.normalizer)
      .map((filter) => [filter.key, filter.normalizer])
  )

  const { state, actions, query } = useActionQueryBuilder()

  const combinedQuery = useCombinedQuery(fixedQuery, actionTabs.query, query)
  const combinations = useStableQuery(
    (tabs ?? []).map((tab) => actionCombination(fixedQuery, tab.query))
  )

  const { result, loading } = useQuery(getActions, {
    key: QUERY_KEY,
    params: [industry, combinedQuery],
    // Only execute the query if there is an active tab to avoid fetching data for nothing.
    executeOnMount: !actionTabs.hasTabs || Boolean(actionTabs.activeTab),
  })

  const { result: countsResult } = useQuery(getActionCounts, {
    key: COUNTS_QUERY_KEY,
    params: [industry, entity.id, combinations, query],
    executeOnMount: combinations.length > 0,
  })
  const counts = countsResult?.data?.counts

  const getFilterOptions = useCallback(
    (filter: ActionFilter) => getActionFilters(filter, industry, combinedQuery),
    [industry, combinedQuery]
  )

  if (actionTabs.redirect) return actionTabs.redirect

  const showEmptyState =
    Boolean(emptyState) &&
    !loading &&
    !state.search &&
    isEmpty(state.filters) &&
    (result?.data?.count ?? 0) === 0

  if (showEmptyState) {
    return emptyState
  }

  return (
    <Main>
      {mainAction && (
        <header>
          <section>
            <Button
              asideX
              size="large"
              iconId={mainAction.icon}
              onClick={mainAction.onAction}
            >
              {mainAction.label}
            </Button>
          </section>
        </header>
      )}

      {actionTabs.hasTabs && (
        <Tabs
          keepSearch
          sticky
          focus={actionTabs.activeTab?.key}
          tabs={(actionTabs.links ?? []).map((link, index) => ({
            ...link,
            count: counts?.[index],
          }))}
        />
      )}

      <Content marginTop={!actionTabs.hasTabs}>
        <ActionBar>
          <ActionBar.Grow>
            <SearchInput value={state.search} onChange={actions.setSearch} />
          </ActionBar.Grow>

          {excelImport && (
            <Button
              iconId="fr-icon-add-line"
              disabled={!entity.canWrite()}
              onClick={() =>
                navigate({ search: location.search, hash: "import" })
              }
            >
              {excelImport.buttonLabel}
            </Button>
          )}
        </ActionBar>

        <FilterMultiSelect2
          filterLabels={filterLabels}
          selected={state.filters}
          onSelect={actions.setFilters}
          getFilterOptions={getFilterOptions}
          normalizers={filterNormalizers}
        />

        {renderQuantityTotal && result?.data?.count ? (
          <RecapQuantity
            text={renderQuantityTotal(
              result.data.count,
              result.data.total_quantity
            )}
          />
        ) : null}

        <Table
          loading={loading}
          columns={visibleColumns}
          rows={result?.data?.results ?? []}
          order={state.order}
          onOrder={actions.setOrder}
          rowLink={(action) => ({
            pathname: location.pathname,
            search: location.search,
            hash: `action/${action.id}`,
          })}
        />
        <Pagination
          defaultPage={query.page}
          total={result?.data?.count ?? 0}
          limit={state.limit}
          onLimit={actions.setLimit}
        />
      </Content>

      {excelImport && entity.canWrite() && (
        <HashRoute
          path="import"
          element={
            <ActionExcelImportDialog
              description={excelImport.description}
              industry={industry}
              fieldLabels={fieldLabels}
            />
          }
        />
      )}

      {fieldsets && (
        <HashRoute
          path="action/:id"
          element={
            <ActionModal
              title={detailTitle}
              fieldsets={fieldsets}
              renderDetailActions={renderDetailActions}
              industry={industry}
            />
          }
        />
      )}
    </Main>
  )
}
