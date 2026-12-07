import { useTranslation } from "react-i18next"
import useEntity from "common/hooks/entity"
import { useRoutes } from "common/hooks/routes"
import { EntityType } from "common/types"
import { MenuSection } from "../sidebar.types"

export const useSolidBiomass = (): MenuSection[] => {
  const { t } = useTranslation()
  const entity = useEntity()
  const routes = useRoutes()

  return [
    {
      title: t("Biomasse"),
      condition: entity.entity_type === EntityType.SolidBiomassEnergyProducer,
      children: [
        {
          path: routes.SOLID_BIOMASS(),
          title: t("Lots"),
          icon: "ri-inbox-archive-line",
          iconActive: "ri-inbox-archive-fill",
        },
      ],
    },
  ]
}
