import { useTranslation } from "react-i18next"

import { ActionColumn } from "traceability/hooks/action-columns"
import { ActionCommands } from "traceability/hooks/use-action-tabs"

export function useColumnCommands(
  tabCommands: ActionCommands | undefined,
  pageCommands: ActionCommands | undefined
): ActionColumn | undefined {
  const { t } = useTranslation()
  const commands = tabCommands ?? pageCommands
  if (!commands) return

  return { header: t("Actions"), cell: commands }
}
