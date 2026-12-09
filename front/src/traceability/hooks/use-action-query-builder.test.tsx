import { act, renderHook } from "@testing-library/react"
import { ReactNode } from "react"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useActionQueryBuilder } from "./use-action-query-builder"

vi.mock("common/hooks/entity", () => ({
  default: () => ({ id: 12 }),
}))

function renderBuilder(url: string) {
  return renderHook(() => useActionQueryBuilder(), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <MemoryRouter initialEntries={[url]}>{children}</MemoryRouter>
    ),
  })
}

describe("useActionQueryBuilder", () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it("drops the page year when no year filter is selected", () => {
    const { result } = renderBuilder("/lots?status=CREATED&site=station")

    expect(result.current.query).not.toHaveProperty("year")
    expect(result.current.query).toMatchObject({
      entity_id: 12,
      page: 1,
      status: ["CREATED"],
      site: ["station"],
    })
  })

  it("sends every selected year and leaves the page year out", () => {
    const { result } = renderBuilder("/lots?year=2023&year=2025&status=CREATED")

    expect(result.current.query.year).toEqual(["2023", "2025"])
    expect(result.current.query.status).toEqual(["CREATED"])
    expect(result.current.query.entity_id).toBe(12)
  })

  it("adds the year filter when the user selects years, then removes it when cleared", () => {
    const { result } = renderBuilder("/lots")

    act(() => {
      result.current.actions.setFilters({
        year: ["2020", "2021"],
        status: ["PENDING"],
      })
    })

    expect(result.current.query.year).toEqual(["2020", "2021"])
    expect(result.current.query.status).toEqual(["PENDING"])

    act(() => {
      result.current.actions.setFilters({ status: ["PENDING"] })
    })

    expect(result.current.query).not.toHaveProperty("year")
    expect(result.current.query.status).toEqual(["PENDING"])
  })
})
