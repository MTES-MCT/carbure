import { useCallback } from "react"
import { useLocation, useNavigate } from "react-router"
import { isEmpty } from "ramda"

import HashRoute from "common/components/hash-route"
import { ActionBar, Content, Main } from "common/components/scaffold"
import { Table } from "common/components/table2"
import { useQuery } from "common/hooks/async"
import { HttpError } from "common/services/api-fetch"
import useEntity from "common/hooks/entity"
import { usePrivateNavigation } from "common/layouts/navigation"
import { Tabs } from "common/components/tabs2"
import { FilterMultiSelect2 } from "common/molecules/filter-multiselect2"
import { RecapQuantity } from "common/molecules/recap-quantity"
import { Button } from "common/components/button2"
import { SearchInput } from "common/components/inputs2"
import { NoResult } from "common/components/no-result2"
import { Notice } from "common/components/notice"
import { Pagination } from "common/components/pagination2"

import { getActionFilters, getActions } from "traceability/api"
import { ActionFilter } from "traceability/types"
import { useActionQueryBuilder } from "traceability/hooks/use-action-query-builder"
import { useCombinedQuery } from "traceability/hooks/use-combined-query"
import { useStableQuery } from "traceability/hooks/use-stable-query"
import { useActionTabs } from "traceability/hooks/use-action-tabs"
import { ActionModal } from "traceability/components/action-modal"
import { ActionExcelImportDialog } from "traceability/components/action-excel-import-dialog"

import { ActionsPageProps } from "./actions-page.types"

export const QUERY_KEY = "traceability-actions"

export const ActionsPage = ({
  listTitle,
  detailTitle,
  fixedQuery: _fixedQuery,
  tabs,
  mainAction,
  renderDetailActions,
  topActions,
  excelImport,
  filters,
  columns,
  fieldsets,
  industry,
  emptyState,
  emptyLabel,
  renderQuantityTotal,
}: ActionsPageProps) => {
  usePrivateNavigation(listTitle)

  const entity = useEntity()
  const location = useLocation()
  const navigate = useNavigate()
  const actionTabs = useActionTabs(tabs)
  const fixedQuery = useStableQuery(_fixedQuery)

  const visibleColumns = [
    ...columns,
    ...(actionTabs.activeTab?.columns ?? []),
  ].filter((column) => column.condition?.(entity) ?? true)

  const visibleFilters = (actionTabs.activeTab?.filters ?? filters).filter(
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

  const { result, loading } = useQuery(getActions, {
    key: QUERY_KEY,
    params: [industry, combinedQuery],
    // Only execute the query if there is an active tab to avoid fetching data for nothing.
    executeOnMount: !actionTabs.hasTabs || Boolean(actionTabs.activeTab),
    // A new response replaces the previous page, so the previous ids no longer apply.
    onSuccess: (_result, { isCurrent }) => {
      if (isCurrent()) actions.setSelection([])
    },
    // An out-of-range page is a 404, which never reaches onSuccess.
    onError: (error, { isCurrent }) => {
      if (!isCurrent()) return
      actions.setSelection([])
      if (
        query.page > 1 &&
        error instanceof HttpError &&
        error.status === 404
      ) {
        actions.setPage(1)
      }
    },
  })

  const count = result?.data?.count ?? 0
  const rows = result?.data?.results ?? []
  const renderTopActions = actionTabs.activeTab?.topActions ?? topActions

  const tabStatus = actionTabs.query.status

  const getFilterOptions = useCallback(
    (filter: ActionFilter) =>
      getActionFilters(filter, industry, combinedQuery).then((options) => {
        // Status options come from the queryset. A tab that already fixes the
        // status keeps the list inside that set: the filters endpoint drops
        // the status param before reading distinct values.
        if (filter !== ActionFilter.status || !tabStatus?.length) return options
        const allowed = new Set<string>(tabStatus)
        return options.filter((option) => allowed.has(String(option)))
      }),
    [industry, combinedQuery, tabStatus]
  )

  if (actionTabs.redirect) return actionTabs.redirect

  const narrowed = Boolean(state.search) || !isEmpty(state.filters)
  const listEmptyLabel = actionTabs.activeTab?.emptyLabel ?? emptyLabel
  const showNoResult = !loading && count === 0 && narrowed
  const showEmptyLabel = !loading && count === 0 && !narrowed && listEmptyLabel

  const showEmptyState =
    Boolean(emptyState) && !loading && !narrowed && count === 0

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
          tabs={actionTabs.links ?? []}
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

        {count > 0 && actionTabs.activeTab?.notice?.(count)}

        {renderQuantityTotal && count ? (
          <RecapQuantity
            text={renderQuantityTotal(count, result?.data?.total_quantity)}
          />
        ) : null}

        {showNoResult && (
          <NoResult filters={state.filters} onFilter={actions.setFilters} />
        )}

        {showEmptyLabel && <Notice title={listEmptyLabel} />}

        {!showNoResult && !showEmptyLabel && (
          <>
            <Table
              loading={loading}
              columns={visibleColumns}
              rows={rows}
              order={state.order}
              onOrder={actions.setOrder}
              hasSelectionColumn={Boolean(renderTopActions)}
              identify={(action) => action.id}
              selected={state.selection}
              onSelect={actions.setSelection}
              topActions={renderTopActions?.(state.selection)}
              rowLink={(action) => ({
                pathname: location.pathname,
                search: location.search,
                hash: `action/${action.id}`,
              })}
            />
            <Pagination
              defaultPage={query.page}
              total={count}
              limit={state.limit}
              onLimit={actions.setLimit}
            />
          </>
        )}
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
              renderDetailActions={
                actionTabs.activeTab?.renderDetailActions ?? renderDetailActions
              }
              industry={industry}
            />
          }
        />
      )}
    </Main>
  )
}
