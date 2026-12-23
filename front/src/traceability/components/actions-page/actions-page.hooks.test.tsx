import {
  cleanup,
  render,
  renderHook,
  screen,
  fireEvent,
} from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Action } from "traceability/types"
import { ActionCommandButtons } from "./action-command-buttons"
import { useColumnCommands } from "./actions-page.hooks"

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (value: string) => value }),
}))

const action = { id: 12 } as Action

afterEach(cleanup)

describe("action commands", () => {
  it("omits the column when there are no commands", () => {
    const { result } = renderHook(() => useColumnCommands([]))
    expect(result.current).toBeUndefined()
  })

  it("renders an accessible icon-only button for the table", () => {
    const onAction = vi.fn()
    render(
      <ActionCommandButtons
        action={action}
        variant="icon"
        commands={[{ key: "transfer", label: "Céder", onAction }]}
      />
    )
    const button = screen.getByRole("button", { name: "Céder" })
    expect(button.textContent).toBe("")
    fireEvent.click(button)
    expect(onAction).toHaveBeenCalledWith(action)
  })

  it("filters commands using the action and enclosing scope and invokes the selected command", () => {
    const onAction = vi.fn()
    const entity = { id: 1 }
    const condition = vi.fn((item: Action) => item.id === 12 && entity.id === 1)
    const { result } = renderHook(() =>
      useColumnCommands([
        { key: "visible", label: "Visible", condition, onAction },
        { key: "hidden", label: "Hidden", condition: () => false, onAction },
      ])
    )
    render(<>{result.current?.cell(action)}</>)
    expect(screen.queryByRole("button", { name: "Hidden" })).toBeNull()
    fireEvent.click(screen.getByRole("button", { name: "Visible" }))
    expect(condition).toHaveBeenCalledWith(action)
    expect(condition).toHaveBeenCalledTimes(1)
    expect(onAction).toHaveBeenCalledWith(action)
  })
})
