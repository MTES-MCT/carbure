import { useSupplyPlanColumns } from "biomethane/pages/supply-plan/components/supply-plan-table/supply-plan-table.hooks"
import { useGetFilterOptions } from "biomethane/pages/supply-plan/supply-plan.hooks"
import {
  BiomethaneSupplyInput,
  BiomethaneSupplyInputFilter,
  BiomethaneSupplyInputQuery,
} from "biomethane/pages/supply-plan/types"
import { Cell, Column } from "common/components/table2"
import { defaultNormalizer } from "common/utils/normalize"
import { useTranslation } from "react-i18next"
import { normalizeBoolean } from "common/utils/normalizers"
import { useGetTariffReferenceLabel } from "biomethane/pages/contract/components/contract-infos/contract-infos.hooks"
import { TariffReference } from "biomethane/pages/contract/types"

export const useGetFiltersOptionsAdmin = (
  query: BiomethaneSupplyInputQuery
) => {
  const { t } = useTranslation()
  const getTariffReferenceLabel = useGetTariffReferenceLabel()
  const {
    getFilterOptions,
    filterLabels: filterLabelsSupplyPlan,
    normalizers: normalizersSupplyPlan,
  } = useGetFilterOptions(query)

  const filterLabels = {
    [BiomethaneSupplyInputFilter.producer_name]: t("Producteur"),
    [BiomethaneSupplyInputFilter.is_red_ii]: t("RED"),
    [BiomethaneSupplyInputFilter.tariff_reference]: t("Arrêté tarifaire"),
  }

  const normalizers = {
    [BiomethaneSupplyInputFilter.producer_name]: (value: string) =>
      defaultNormalizer(value),
    [BiomethaneSupplyInputFilter.is_red_ii]: (value: boolean | string) =>
      normalizeBoolean(String(value)),
    [BiomethaneSupplyInputFilter.tariff_reference]: (value: string) => ({
      value,
      label: getTariffReferenceLabel(value as TariffReference),
    }),
  }

  return {
    filterLabels: {
      ...filterLabels,
      ...filterLabelsSupplyPlan,
    },
    normalizers: {
      ...normalizersSupplyPlan,
      ...normalizers,
    },
    getFilterOptions,
  }
}

export const useSupplyInputsColumnsAdmin = () => {
  const { t } = useTranslation()
  const _columns = useSupplyPlanColumns()

  const columns: Column<BiomethaneSupplyInput>[] = [
    {
      header: t("Producteur"),
      cell: (input) => <Cell text={input.producer?.name} />,
    },
  ]

  return [...columns, ..._columns]
}
