import { useTranslation } from "react-i18next"

import { Cell } from "common/components/table2"
import { formatReduction } from "solid-biomass/utils/formatters"
import { Action } from "traceability/types"

export const GhgReductionCell = ({ action }: { action: Action }) => {
  const { t } = useTranslation()

  const heatLabel = action.ghg_reduction_heat
    ? `${t("Chaleur")} : ${formatReduction(action.ghg_reduction_heat)}`
    : ""

  const electricityLabel = action.ghg_reduction_electricity
    ? `${t("Électricité")} : ${formatReduction(action.ghg_reduction_electricity)}`
    : ""

  if (!heatLabel && !electricityLabel) return <Cell text="-" />

  return (
    <Cell
      tooltipText={[heatLabel, electricityLabel].filter(Boolean).join(" / ")}
      text={
        <>
          {heatLabel && <span>{heatLabel}</span>}
          {electricityLabel && <span>{electricityLabel}</span>}
        </>
      }
    />
  )
}
