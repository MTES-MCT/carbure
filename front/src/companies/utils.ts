import { EntityType } from "common/types"

interface EntityWithType {
  entity_type: EntityType | undefined
}

export function hasInstallation(entity: EntityWithType | undefined): boolean {
  return (
    entity?.entity_type === EntityType.Producteur_de_biom_thane ||
    entity?.entity_type === EntityType.SolidBiomassEnergyProducer
  )
}

export function hasCertificate(entity: EntityWithType | undefined): boolean {
  return (
    entity?.entity_type !== undefined &&
    entity.entity_type !== EntityType.Airline &&
    entity.entity_type !== EntityType.CPO
  )
}
