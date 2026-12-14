import useEntity from "common/hooks/entity"
import { ExternalAdminPages } from "common/types"

export const useH2Permissions = () => {
  const entity = useEntity()

  const canAccessAdmin =
    entity.isExternal && entity.hasAdminRight(ExternalAdminPages.H2)

  const canAccessModule =
    entity.isHRS || canAccessAdmin || entity.is_tiruert_liable

  const canWriteStations = entity.canWrite() && !canAccessAdmin

  // A station emits the first transfer. A liable holder cedes or retires a certificate they hold.
  const canValidateCertificates =
    entity.canWrite() &&
    !canAccessAdmin &&
    (entity.isHRS || entity.is_tiruert_liable)

  return {
    canAccessModule,
    canAccessAdmin,
    canWriteStations,
    canValidateCertificates,
  }
}
