import { FrIconClassName } from "@codegouvfr/react-dsfr"
import { ReactNode } from "react"

import { ActionColumn } from "traceability/hooks/action-columns"
import { ActionFieldset } from "traceability/hooks/action-fields"
import { ActionFilterDisplay } from "traceability/hooks/use-action-filters"
import { ActionCommands, ActionTab } from "traceability/hooks/use-action-tabs"
import { Action, ActionIndustry, ActionQuery } from "traceability/types"

export type { ActionCommands, ActionTab }

export type ActionButton = {
  icon?: FrIconClassName
  label: string
  onAction: () => void
}

export type ExcelImportConfig = {
  buttonLabel: string
  description: ReactNode

  // Temporary attribute to add labels to the fields of the excel import that are not stored on the Action model (ex: lot_id, batch_id, etc..)
  fieldLabels?: Record<string, string>
}

export type ActionsPageProps = {
  listTitle: string
  detailTitle: string
  fixedQuery: Partial<ActionQuery>
  tabs?: ActionTab[]
  // Last column of every tab. A tab's commands replaces it.
  commands?: ActionCommands
  mainAction?: ActionButton
  renderDetailActions?: (action: Action) => ReactNode
  excelImport?: ExcelImportConfig
  filters: ActionFilterDisplay[]
  columns: ActionColumn[]
  fieldsets?: ActionFieldset[]
  industry: ActionIndustry
  createAction?: ActionButton
  emptyState?: ReactNode
  // Shown instead of the table when the list has no row and no search or filter.
  // A tab emptyLabel takes precedence. emptyState still replaces the whole page.
  emptyLabel?: string
  renderQuantityTotal?: (
    count: number,
    total?: string,
    totalAvailable?: string
  ) => ReactNode
}
