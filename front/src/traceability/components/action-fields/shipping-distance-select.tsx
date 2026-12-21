import { Select } from "common/components/selects2"
import { formatShippingDistance } from "traceability/utils/formatters"

export type ShippingDistanceOptions = {
  ranges: { min: number; max: number | null }[]
}

type ShippingDistanceSelectProps = ShippingDistanceOptions & {
  min?: number | null
  max?: number | null
  onChange: (range: { min: number; max: number | null }) => void
  label?: string
  readOnly?: boolean
}

export function ShippingDistanceSelect({
  min,
  max,
  onChange,
  ranges,
  ...props
}: ShippingDistanceSelectProps) {
  const distance = formatShippingDistance(min, max)

  const selected = ranges.findIndex(
    (range) => range.min === min && range.max === (max ?? null)
  )

  return (
    <Select
      {...props}
      variant="form"
      readOnlyValue={distance ? `${distance} km` : "-"}
      value={selected < 0 ? undefined : String(selected)}
      options={ranges.map(({ min, max }, index) => ({
        value: String(index),
        label: `${formatShippingDistance(min, max)} km`,
      }))}
      onChange={(value) => {
        if (value === undefined) return
        const range = ranges[Number(value)]
        if (!range) return
        onChange(range)
      }}
    />
  )
}
