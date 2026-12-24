import { useTranslation } from "react-i18next"

import { Cell } from "common/components/table2"
import { formatReduction } from "solid-biomass/utils/formatters"
import { Action } from "traceability/types"

export const GhgReductionCell = ({ action }: { action: Action }) => {
  const { t } = useTranslation()
  const heat = action.ghg_reduction_heat
  const electricity = action.ghg_reduction_electricity

  if (heat == null || electricity == null) {
    return <Cell text={formatReduction(heat ?? electricity)} />
  }

  const heatLabel = `${t("Chaleur")} : ${formatReduction(heat)}`
  const electricityLabel = `${t("Électricité")} : ${formatReduction(electricity)}`

  return (
    <Cell
      tooltipText={`${heatLabel} / ${electricityLabel}`}
      text={
        <>
          <span>{heatLabel}</span>
          <span>{electricityLabel}</span>
        </>
      }
    />
  )
}
