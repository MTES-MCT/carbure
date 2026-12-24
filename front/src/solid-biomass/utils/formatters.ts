import { formatPercentage } from "common/utils/formatters"

export function formatReduction(value: string | null | undefined) {
  return value == null || value === "" ? "-" : formatPercentage(Number(value))
}
