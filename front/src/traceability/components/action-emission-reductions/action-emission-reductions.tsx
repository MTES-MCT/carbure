import { useTranslation } from "react-i18next"

import { Dialog } from "common/components/dialog2"
import { Divider } from "common/components/scaffold"
import { formatPercentage } from "common/utils/formatters"
import { ActionDecimalInput } from "traceability/components/action-decimal-input"
import { useGhgEmissionTitles } from "traceability/hooks/use-ghg-emission-titles"
import { Action, ActionEmissionField } from "traceability/types"
import {
  ACTION_EMISSIONS_UNIT,
  formatActionDecimal,
  formatUnitActionDecimal,
} from "traceability/utils/formatters"

import css from "./action-emission-reductions.module.css"

const EMISSION_FIELDS: readonly ActionEmissionField[] = [
  "eec",
  "el",
  "ei",
  "ep",
  "etd",
  "eu",
]

const REDUCTION_FIELDS: readonly ActionEmissionField[] = [
  "esca",
  "eccs",
  "eccr",
]

const DEFAULT_EMISSION_FIELDS = [...EMISSION_FIELDS, ...REDUCTION_FIELDS]

const COLUMNS = [EMISSION_FIELDS, REDUCTION_FIELDS]

type ActionEmissionReductionsProps = {
  action: Action
  emissionFields?: readonly ActionEmissionField[]
}

export const ActionEmissionReductions = ({
  action,
  emissionFields = DEFAULT_EMISSION_FIELDS,
}: ActionEmissionReductionsProps) => {
  const { t } = useTranslation()
  const emissionTitles = useGhgEmissionTitles()

  return (
    <Dialog.Section label={t("Réductions des émissions")}>
      <div className={css.emissions}>
        {COLUMNS.map((fields, index) => (
          <div key={index} className={css.column}>
            {emissionFields
              .filter((field) => fields.includes(field))
              .map((field) => (
                <ActionDecimalInput
                  key={field}
                  label={field.toUpperCase()}
                  value={action.total_emissions?.[field]}
                  readOnlyValue={
                    formatActionDecimal(action.total_emissions?.[field]) || "—"
                  }
                  title={emissionTitles[field]}
                  hasTooltip
                  readOnly
                />
              ))}
          </div>
        ))}
      </div>

      <Divider noMargin />

      <ActionDecimalInput
        label={t("Total des émissions GES")}
        value={action.total_emissions?.total}
        readOnlyValue={
          formatUnitActionDecimal(
            action.total_emissions?.total,
            ACTION_EMISSIONS_UNIT
          ) || "—"
        }
        readOnly
      />
      {action.ghg_reduction_heat != null && (
        <ActionDecimalInput
          label={t("Réduction GES chaleur")}
          value={action.ghg_reduction_heat}
          readOnlyValue={formatPercentage(Number(action.ghg_reduction_heat))}
          readOnly
        />
      )}
      {action.ghg_reduction_electricity != null && (
        <ActionDecimalInput
          label={t("Réduction GES électricité")}
          value={action.ghg_reduction_electricity}
          readOnlyValue={formatPercentage(
            Number(action.ghg_reduction_electricity)
          )}
          readOnly
        />
      )}
    </Dialog.Section>
  )
}
