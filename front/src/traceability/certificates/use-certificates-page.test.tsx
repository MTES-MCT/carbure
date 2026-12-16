import { renderHook } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { ActionFilter } from "traceability/types"

import { useCertificatesPage } from "./use-certificates-page"

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (value: string) => value }),
}))

describe("useCertificatesPage", () => {
  it("exposes each volume tab so a page can place it", () => {
    const { result } = renderHook(() => useCertificatesPage())

    expect(result.current.tabs.available).toMatchObject({
      key: "available",
      label: "Disponibles",
      query: { quantity_available: true },
      emptyLabel: "Aucun certificat disponible.",
    })
    expect(result.current.tabs.history).toMatchObject({
      key: "history",
      label: "Historique",
      query: { quantity_available: false },
      emptyLabel: "Aucun certificat vidé.",
    })
    expect(result.current.tabs.available.columns).toEqual([
      result.current.columns.availableStatus,
      ...result.current.defaultColumns,
    ])
    expect(result.current.tabs.history.columns?.[0]).toBe(
      result.current.columns.emptiedStatus
    )
  })

  it("exposes the default filters so a page can add one", () => {
    const { result } = renderHook(() => useCertificatesPage())

    expect(result.current.defaultFilters.map((filter) => filter.key)).toEqual([
      ActionFilter.year,
      ActionFilter.period,
      ActionFilter.origin_material,
      ActionFilter.sender,
    ])
    expect(result.current.filters.status.key).toBe(ActionFilter.status)
  })

  it("merges a label override into the columns, filters and fields", () => {
    const { result } = renderHook(() =>
      useCertificatesPage({
        columns: { previous_material: { header: "Nature d'H2" } },
        filters: { origin_material: { label: "Nature d'H2" } },
        fields: { working_date: { label: "Date de création" } },
      })
    )

    const previousMaterial = result.current.columns.previous_material
    expect(previousMaterial.header).toBe("Nature d'H2")
    expect(previousMaterial.cell).toEqual(expect.any(Function))
    expect(result.current.tabs.available.columns).toContain(previousMaterial)
    expect(result.current.filters.origin_material.label).toBe("Nature d'H2")
    expect(result.current.filters.year.label).toBe("Année")
    expect(
      result.current.fieldsets[0]?.fields.find(
        (field) => field.key === "working_date"
      )?.label
    ).toBe("Date de création")
  })
})
