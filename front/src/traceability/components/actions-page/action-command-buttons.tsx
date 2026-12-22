import { Button } from "common/components/button2"
import { Action } from "traceability/types"
import { ActionCommands } from "./actions-page.types"

export function ActionCommandButtons({
  action,
  commands,
  variant = "default",
}: {
  action: Action
  commands: ActionCommands
  variant?: "default" | "icon"
}) {
  return (
    <>
      {commands
        .filter((command) => command.condition?.(action) ?? true)
        .map((command) => {
          const buttonProps = {
            captive: true,
            priority: "secondary" as const,
            customPriority: command.customPriority,
            iconId: command.icon ?? "fr-icon-arrow-right-line",
            onClick: () => command.onAction(action),
          }

          return variant === "icon" ? (
            <Button
              key={command.key}
              {...buttonProps}
              size="small"
              title={command.label}
            />
          ) : (
            <Button key={command.key} {...buttonProps}>
              {command.label}
            </Button>
          )
        })}
    </>
  )
}
