import { FrIconClassName } from "@codegouvfr/react-dsfr"
import { ReactNode } from "react"

import { ActionColumn } from "traceability/hooks/action-columns"
import { ActionFieldset } from "traceability/hooks/action-fields"
import { ActionFilterDisplay } from "traceability/hooks/use-action-filters"
import { ActionTab } from "traceability/hooks/use-action-tabs"
import {
  Action,
  ActionEmissionField,
  ActionIndustry,
  ActionQuery,
} from "traceability/types"

export type { ActionTab }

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
  mainAction?: ActionButton
  renderDetailActions?: (action: Action) => ReactNode
  excelImport?: ExcelImportConfig
  filters: ActionFilterDisplay[]
  columns: ActionColumn[]
  fieldsets?: ActionFieldset[]
  // Detail posts, in order within each emission/reduction column. Omit for all; [] shows only the total.
  emissionFields?: readonly ActionEmissionField[]
  industry: ActionIndustry
  createAction?: ActionButton
  emptyState?: ReactNode
  // Shown instead of the table when the list has no row and no search or filter.
  // A tab emptyLabel takes precedence. emptyState still replaces the whole page.
  emptyLabel?: string
  renderQuantityTotal?: (count: number, total?: string) => ReactNode
}
