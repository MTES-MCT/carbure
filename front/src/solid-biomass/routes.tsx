import { lazy } from "react"
import { Navigate, Route, Routes } from "react-router"

const LotsPage = lazy(() => import("solid-biomass/pages/lots"))

export const SolidBiomassRoutes = () => (
  <Routes>
    <Route path="lots" element={<LotsPage />} />
    <Route path="*" element={<Navigate replace to="../solid-biomass/lots" />} />
  </Routes>
)
