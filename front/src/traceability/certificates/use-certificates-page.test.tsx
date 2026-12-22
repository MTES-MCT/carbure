import { renderHook } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { ActionFilter } from "traceability/types"

import { useCertificatesPage } from "./use-certificates-page"

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (value: string) => value }),
}))

describe("useCertificatesPage", () => {
  it("composes shared columns and filters with the available and history tabs", () => {
    const { result } = renderHook(() => useCertificatesPage())

    expect(result.current.columns.map((column) => column.header)).toEqual([
      "Émetteur",
      "Destinataire",
      "N° d'identifiant Carbure",
      "Dernière matière déclarée",
      "Période",
      "Emissions",
      "Quantité restante",
    ])
    expect(result.current.filters.map((filter) => filter.key)).toEqual([
      ActionFilter.year,
      ActionFilter.period,
      ActionFilter.origin_material,
      ActionFilter.sender,
      ActionFilter.recipient,
    ])
    expect(result.current.tabs).toEqual([
      expect.objectContaining({
        key: "available",
        query: { quantity_available: true },
        leadingColumns: [expect.objectContaining({ header: "Statut" })],
      }),
      expect.objectContaining({
        key: "history",
        query: { quantity_available: false },
        leadingColumns: [expect.objectContaining({ header: "Statut" })],
      }),
    ])
  })

  it("applies overrides to the composed columns, filters and fields", () => {
    const { result } = renderHook(() =>
      useCertificatesPage({
        columns: { previous_material: { header: "Nature d'H2" } },
        filters: { origin_material: { label: "Nature d'H2" } },
        fields: { working_date: { label: "Date de création" } },
      })
    )

    expect(
      result.current.columns.find(
        (column) => column.key === "previous_material"
      )
    ).toEqual(
      expect.objectContaining({
        header: "Nature d'H2",
        cell: expect.any(Function),
      })
    )
    expect(
      result.current.filters.find(
        (filter) => filter.key === ActionFilter.origin_material
      )?.label
    ).toBe("Nature d'H2")
    expect(
      result.current.filters.find((filter) => filter.key === ActionFilter.year)
        ?.label
    ).toBe("Année")
    expect(
      result.current.fieldsets
        .flatMap((fieldset) => fieldset.fields)
        .find((field) => field.key === "working_date")
    ).toEqual(
      expect.objectContaining({
        label: "Date de création",
        field: expect.any(Function),
      })
    )
  })
})
