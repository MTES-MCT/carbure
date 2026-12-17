import { describe, expect, it } from "vitest"

import { ActionStatus, ActionType } from "traceability/types"

import { optionsWithinQuery } from "./scope-query-filters"

const sent = {
  type: [ActionType.TRANSFER],
  status: [ActionStatus.PENDING, ActionStatus.REJECTED],
}

describe("optionsWithinQuery", () => {
  it("drops choices outside the query", () => {
    expect(
      optionsWithinQuery(
        [ActionStatus.ACCEPTED, ActionStatus.PENDING, ActionStatus.DELETED],
        sent,
        "status"
      )
    ).toEqual([ActionStatus.PENDING])
  })

  it("keeps every choice when the query does not constrain the filter", () => {
    expect(
      optionsWithinQuery(
        [ActionStatus.ACCEPTED, ActionStatus.PENDING],
        sent,
        "year"
      )
    ).toEqual([ActionStatus.ACCEPTED, ActionStatus.PENDING])
    expect(
      optionsWithinQuery(
        [ActionStatus.ACCEPTED, ActionStatus.PENDING],
        { status: [] },
        "status"
      )
    ).toEqual([ActionStatus.ACCEPTED, ActionStatus.PENDING])
  })
})
