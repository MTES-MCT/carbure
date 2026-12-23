import { ActionColumn } from "traceability/hooks/action-columns"
import { ActionCommands } from "./actions-page.types"
import { ActionCommandButtons } from "./action-command-buttons"

export function useColumnCommands(
  commands?: ActionCommands
): ActionColumn | undefined {
  if (!commands?.length) return

  return {
    style: {
      // Reserve 2rem per small icon button and 2rem for cell padding.
      flex: `0 0 ${Math.max(5, commands.length * 2 + 2)}rem`,
      whiteSpace: "nowrap",
    },
    cell: (action) => (
      <ActionCommandButtons
        action={action}
        commands={commands.filter(
          (command) => command.condition?.(action) ?? true
        )}
        variant="icon"
      />
    ),
  }
}
