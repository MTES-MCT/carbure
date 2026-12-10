import { describe, expect, it } from "vitest"

import { ActionOrderBy, ActionStatus, ActionType } from "traceability/types"
import { actionCombination } from "./action-combinations"

describe("actionCombination", () => {
  it("keeps a tab filter when the page query leaves it undefined", () => {
    const combination = actionCombination(
      {
        type: [ActionType.VALORIZE],
        status: [ActionStatus.CREATED],
        quantity_available: true,
      },
      { status: undefined, search: undefined }
    )

    expect(combination).toEqual({
      type: [ActionType.VALORIZE],
      status: [ActionStatus.CREATED],
      quantity_available: true,
    })
  })

  it("lets the page filters override the tab and repeats them on purpose", () => {
    const combination = actionCombination(
      { type: [ActionType.TRANSFER], status: [ActionStatus.PENDING] },
      { year: ["2024"], search: "CERT", origin_material: ["renewable"] }
    )

    expect(combination).toEqual({
      type: [ActionType.TRANSFER],
      status: [ActionStatus.PENDING],
      year: ["2024"],
      origin_material: ["renewable"],
    })
  })

  it("drops the request fields", () => {
    const combination = actionCombination({
      entity_id: 4,
      page: 2,
      page_size: 10,
      order_by: [ActionOrderBy.ValueMinusworking_date],
      search: "CERT",
      type: [ActionType.VALORIZE],
    })

    expect(combination).toEqual({ type: [ActionType.VALORIZE] })
  })
})
