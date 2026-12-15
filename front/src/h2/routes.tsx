import useEntity from "common/hooks/entity"
import { lazy } from "react"
import { Navigate, Outlet, Route, Routes } from "react-router"
import { useH2Permissions } from "./hooks/use-h2-permissions"

const StationsPage = lazy(() => import("h2/pages/stations"))
const LotsPage = lazy(() => import("h2/pages/lots"))
const BalancePage = lazy(() => import("h2/pages/balance"))
const OperationsPage = lazy(() => import("h2/pages/operations"))
const AdminLotsPage = lazy(() => import("h2/pages/admin/lots"))
const AdminCertificatesPage = lazy(() => import("h2/pages/admin/certificates"))

const H2AdminRoutes = () => {
  return (
    <Routes>
      <Route path="admin" element={<Outlet />}>
        <Route path="lots" element={<AdminLotsPage />} />
        <Route path="stations" element={<StationsPage />} />
        <Route path="certificates/:tab?" element={<AdminCertificatesPage />} />
      </Route>
      <Route path="*" element={<Navigate replace to="../admin/lots" />} />
    </Routes>
  )
}

export const H2Routes = () => {
  const { isHRS, is_tiruert_liable: isLiable } = useEntity()
  const { canAccessAdmin } = useH2Permissions()

  if (canAccessAdmin) return <H2AdminRoutes />

  if (isHRS) {
    return (
      <Routes>
        <Route path="stations" element={<StationsPage />} />
        <Route path="lots" element={<LotsPage />} />
        <Route path="balance/:tab?" element={<BalancePage />} />
        <Route path="operations/:tab?" element={<OperationsPage />} />
        <Route
          path="certificates/*"
          element={<Navigate replace to="../balance" />}
        />
        <Route path="*" element={<Navigate replace to="../stations" />} />
      </Routes>
    )
  }

  if (isLiable) {
    return (
      <Routes>
        <Route path="balance/:tab?" element={<BalancePage />} />
        <Route path="operations/:tab?" element={<OperationsPage />} />
        <Route path="*" element={<Navigate replace to="../balance" />} />
      </Routes>
    )
  }

  return null
}
