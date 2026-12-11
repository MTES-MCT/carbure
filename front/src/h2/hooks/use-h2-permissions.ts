import useEntity from "common/hooks/entity"
import { ExternalAdminPages } from "common/types"

export const useH2Permissions = () => {
  const entity = useEntity()

  const canAccessAdmin =
    entity.isExternal && entity.hasAdminRight(ExternalAdminPages.H2)

  const canAccessModule =
    entity.isHRS || canAccessAdmin || entity.is_tiruert_liable

  const canWriteStations = entity.canWrite() && !canAccessAdmin

  const canValidateCertificates = entity.canWrite() && !canAccessAdmin

  return {
    canAccessModule,
    canAccessAdmin,
    canWriteStations,
    canValidateCertificates,
  }
}
