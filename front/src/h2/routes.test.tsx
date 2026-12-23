import { cleanup, render, screen } from "@testing-library/react"
import { Suspense } from "react"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { H2Routes } from "./routes"

const access = vi.hoisted(() => ({
  isHRS: false,
  is_tiruert_liable: false,
  canAccessAdmin: false,
}))

vi.mock("common/hooks/entity", () => ({ default: () => access }))
vi.mock("./hooks/use-h2-permissions", () => ({
  useH2Permissions: () => access,
}))
vi.mock("h2/pages/stations", () => ({ default: () => <p>Stations</p> }))
vi.mock("h2/pages/lots", () => ({ default: () => <p>Lots</p> }))
vi.mock("h2/pages/certificates", () => ({
  default: () => <p>Certificats</p>,
}))

function CurrentPath() {
  return <output data-testid="path">{useLocation().pathname}</output>
}

afterEach(cleanup)

describe("H2Routes", () => {
  it.each([
    ["admin", "stations", "Stations", "stations"],
    ["admin", "lots", "Lots", "lots"],
    ["admin", "certificates/history", "Certificats", "certificates/history"],
    ["admin", "", "Lots", "lots"],
    ["station", "", "Stations", "stations"],
    ["station", "lots", "Lots", "lots"],
    ["redevable", "", "Certificats", "certificates"],
    [
      "redevable",
      "certificates/history",
      "Certificats",
      "certificates/history",
    ],
    ["redevable", "lots", "Certificats", "certificates"],
    ["redevable", "stations", "Certificats", "certificates"],
  ])(
    "routes %s from /%s to %s at /%s",
    async (role, initialPath, page, expectedPath) => {
      access.canAccessAdmin = role === "admin"
      access.isHRS = role === "station"
      access.is_tiruert_liable = role === "redevable"

      render(
        <MemoryRouter initialEntries={[`/org/1/h2/${initialPath}`]}>
          <Suspense fallback={<p>Chargement</p>}>
            <Routes>
              <Route path="/org/:entityId/h2/*" element={<H2Routes />} />
            </Routes>
          </Suspense>
          <CurrentPath />
        </MemoryRouter>
      )

      expect(await screen.findByText(page)).toBeTruthy()
      expect(screen.getByTestId("path").textContent).toBe(
        `/org/1/h2/${expectedPath}`
      )
    }
  )
})
