import useEntity from "common/hooks/entity"
import { lazy } from "react"
import { Navigate, Route, Routes } from "react-router"
import { useH2Permissions } from "./hooks/use-h2-permissions"

const StationsPage = lazy(() => import("h2/pages/stations"))
const LotsPage = lazy(() => import("h2/pages/lots"))
const CertificatesPage = lazy(() => import("h2/pages/certificates"))

export const H2Routes = () => {
  const { isHRS, is_tiruert_liable: isLiable } = useEntity()
  const { canAccessAdmin } = useH2Permissions()

  if (canAccessAdmin || isHRS) {
    return (
      <Routes>
        <Route path="stations" element={<StationsPage />} />
        <Route path="lots" element={<LotsPage />} />
        <Route path="certificates/:tab?" element={<CertificatesPage />} />
        <Route
          path="*"
          element={
            <Navigate replace to={canAccessAdmin ? "../lots" : "../stations"} />
          }
        />
      </Routes>
    )
  }

  if (isLiable) {
    return (
      <Routes>
        <Route path="certificates/:tab?" element={<CertificatesPage />} />
        <Route path="*" element={<Navigate replace to="../certificates" />} />
      </Routes>
    )
  }

  return null
}
