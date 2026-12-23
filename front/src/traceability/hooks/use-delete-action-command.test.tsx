import { cleanup, renderHook } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { Action, ActionStatus, ActionType } from "traceability/types"
import { useDeleteActionCommand } from "./use-delete-action-command"

const entity = vi.hoisted(() => ({
  isHRS: false,
  canWrite: (): boolean => true,
}))

vi.mock("common/hooks/entity", () => ({ default: () => entity }))
vi.mock("react-router", () => ({
  useNavigate: () => vi.fn(),
  useLocation: () => ({ search: "" }),
}))
vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (value: string) => value }),
}))
vi.mock("common/components/dialog2", () => ({ Confirm: () => null }))
vi.mock("common/components/notifications", () => ({
  useNotify: () => vi.fn(),
  useNotifyError: () => vi.fn(),
}))
vi.mock("common/components/portal", () => ({ usePortal: () => vi.fn() }))
vi.mock("common/hooks/async", () => ({
  useMutation: () => ({ execute: vi.fn() }),
}))
vi.mock("traceability/api", () => ({ deleteAction: vi.fn() }))
vi.mock("traceability/components/actions-page", () => ({
  QUERY_KEY: "traceability-actions",
}))

afterEach(cleanup)

describe("useDeleteActionCommand", () => {
  it.each([
    ["station en écriture", true, true, true],
    ["station en lecture seule", true, false, false],
    ["administration en écriture", false, true, false],
    ["administration externe en écriture", false, true, false],
    ["redevable en écriture", false, true, false],
  ])(
    "%s : visibilité de la suppression des lots en attente et rejetés",
    (_role, isHRS, canWrite, expected) => {
      entity.isHRS = isHRS
      entity.canWrite = () => canWrite

      const { result } = renderHook(() => useDeleteActionCommand())

      expect(result.current.hidden).toBe(!expected)
      for (const status of [ActionStatus.PENDING, ActionStatus.REJECTED]) {
        const action = { type: ActionType.CONSUME, status } as Action
        expect(result.current.condition?.(action)).toBe(true)
      }
    }
  )

  it("keeps accepted lots and certificates out of the deletion command", () => {
    entity.isHRS = true
    entity.canWrite = () => true

    const { result } = renderHook(() => useDeleteActionCommand())

    expect(
      result.current.condition?.({
        type: ActionType.CONSUME,
        status: ActionStatus.ACCEPTED,
      } as Action)
    ).toBe(false)
    expect(
      result.current.condition?.({
        type: ActionType.VALORIZE,
        status: ActionStatus.PENDING,
      } as Action)
    ).toBe(false)
  })
})
