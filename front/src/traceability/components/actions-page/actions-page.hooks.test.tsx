import { renderHook } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { Action } from "traceability/types"

import { useColumnCommands } from "./actions-page.hooks"

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (value: string) => value }),
}))

const pageCommands = (action: Action) => action.carbure_id
const tabCommands = () => "onglet"

describe("useColumnCommands", () => {
  it("returns nothing when no commands are defined", () => {
    const { result } = renderHook(() => useColumnCommands(undefined, undefined))

    expect(result.current).toBeUndefined()
  })

  it("builds the page commands column", () => {
    const { result } = renderHook(() =>
      useColumnCommands(undefined, pageCommands)
    )

    expect(result.current?.header).toBe("Actions")
    expect(result.current?.cell).toBe(pageCommands)
  })

  it("uses the tab commands instead of the page commands", () => {
    const { result } = renderHook(() =>
      useColumnCommands(tabCommands, pageCommands)
    )

    expect(result.current?.cell).toBe(tabCommands)
  })
})
