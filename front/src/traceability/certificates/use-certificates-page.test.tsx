import { renderHook } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { ActionFilter } from "traceability/types"

import { useCertificatesPage } from "./use-certificates-page"

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (value: string) => value }),
}))

describe("useCertificatesPage", () => {
  it("exposes each volume tab without columns", () => {
    const { result } = renderHook(() => useCertificatesPage())

    expect(result.current.tabs.available).toEqual({
      key: "available",
      label: "Disponibles",
      query: { quantity_available: true },
      emptyLabel: "Aucun certificat disponible.",
    })
    expect(result.current.tabs.history).toEqual({
      key: "history",
      label: "Historique",
      query: { quantity_available: false },
      emptyLabel: "Aucun certificat vidé.",
    })
  })

  it("exposes the catalogs so a page can choose its columns and filters", () => {
    const { result } = renderHook(() => useCertificatesPage())

    expect(result.current.columns.sender.header).toBe("Émetteur")
    expect(result.current.columns.recipient.header).toBe("Destinataire")
    expect(result.current.filters.year.key).toBe(ActionFilter.year)
    expect(result.current.filters.sender.key).toBe(ActionFilter.sender)
    expect(result.current.filters.recipient.key).toBe(ActionFilter.recipient)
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
    expect(result.current.filters.origin_material.label).toBe("Nature d'H2")
    expect(result.current.filters.year.label).toBe("Année")
    expect(result.current.fields.working_date.label).toBe("Date de création")
    expect(result.current.fields.working_date.field).toEqual(
      expect.any(Function)
    )
  })
})
