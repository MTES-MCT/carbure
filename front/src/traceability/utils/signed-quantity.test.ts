import { describe, expect, it } from "vitest"

import { Action, ActionStatus, ActionType } from "traceability/types"
import { isCreditQuantity, isDebitQuantity } from "./signed-quantity"

const ME = 1
const OTHER = 2

function line(overrides: {
  type?: Action["type"]
  status?: ActionStatus
  holderId: number
  parentHolderId?: number
}): Action {
  return {
    type: overrides.type ?? ActionType.TRANSFER,
    status: overrides.status ?? ActionStatus.PENDING,
    holder: { id: overrides.holderId },
    parent:
      overrides.parentHolderId === undefined
        ? null
        : { holder: { id: overrides.parentHolderId } },
  } as Action
}

describe("signed quantity", () => {
  it("credits a valorization I hold, even when I also hold the parent lot", () => {
    const action = line({
      type: ActionType.VALORIZE,
      holderId: ME,
      parentHolderId: ME,
    })

    expect(isCreditQuantity(action, ME)).toBe(true)
    expect(isDebitQuantity(action, ME)).toBe(false)
  })

  it("credits a transfer I receive, pending, accepted or refused", () => {
    for (const status of [
      ActionStatus.PENDING,
      ActionStatus.ACCEPTED,
      ActionStatus.REJECTED,
    ]) {
      const action = line({ holderId: ME, parentHolderId: OTHER, status })

      expect(isCreditQuantity(action, ME)).toBe(true)
    }
  })

  it("debits a transfer I sent, whatever its status", () => {
    for (const status of [
      ActionStatus.PENDING,
      ActionStatus.ACCEPTED,
      ActionStatus.REJECTED,
      ActionStatus.DELETED,
    ]) {
      const action = line({ holderId: OTHER, parentHolderId: ME, status })

      expect(isDebitQuantity(action, ME)).toBe(true)
    }
  })

  it("debits a consumption that stays with me", () => {
    const action = line({ holderId: ME, parentHolderId: ME })
    action.type = "RETIRE" as Action["type"]

    expect(isDebitQuantity(action, ME)).toBe(true)
    expect(isCreditQuantity(action, ME)).toBe(false)
  })
})
