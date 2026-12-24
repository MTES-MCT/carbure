import { useTranslation } from "react-i18next"

import { findEnabledEntities, findSites } from "common/api"
import { Autocomplete } from "common/components/autocomplete2"
import { FormManager } from "common/components/form2"
import { DateInput, NumberInput, TextInput } from "common/components/inputs2"
import { Select } from "common/components/selects2"
import { EntityManager } from "common/hooks/entity"
import { AutoCompleteCountries } from "common/molecules/autocomplete-countries"
import { EntityPreview } from "common/types"
import { normalizeEntityPreview } from "common/utils/normalizers"
import { formatDate } from "common/utils/formatters"
import { SiteTypeEnum } from "api-schema"
import {
  Action,
  ActionHolder,
  ActionShippingMethod,
  ActionSite,
  ActionTotalEmissions,
  InheritedFieldKey,
} from "traceability/types"
import { normalizeActionSite } from "traceability/normalizers"
import { ActionDecimalInput } from "traceability/components/action-decimal-input"
import { useGhgEmissionTitles } from "traceability/hooks/use-ghg-emission-titles"
import { materialField } from "./material-field"
import {
  ShippingDistanceSelect,
  ShippingDistanceOptions,
} from "traceability/components/action-fields"
import {
  ACTION_EMISSIONS_UNIT,
  formatUnitActionDecimal,
} from "traceability/utils/formatters"

export type ActionFieldConfig = {
  form: FormManager<Partial<Action>>
  props: { readOnly?: boolean; label?: string }
  options?: Record<string, unknown>
}

type CustomFieldKey = "material_category" | "shipping_distance_range"

export type ActionField = {
  key: keyof Partial<Action> | InheritedFieldKey | CustomFieldKey
  label: string
  field: (config: ActionFieldConfig) => React.ReactNode
  condition?: (entity: EntityManager) => boolean
  options?: Record<string, unknown>
}

export type ActionFieldset = {
  legend: string
  fields: ActionField[]
}

export type ActionSiteFieldOptions = {
  siteTypes?: SiteTypeEnum[]
}

export function useActionFields() {
  const { t } = useTranslation()
  const emissionTitles = useGhgEmissionTitles()

  function emissionField(
    key: Exclude<keyof ActionTotalEmissions, "total">,
    label: string
  ): ActionField {
    return {
      key,
      label,
      field: ({ form, props }) => (
        <ActionDecimalInput
          {...props}
          hasTooltip
          title={emissionTitles[key]}
          {...form.bind(key, { value: form.value.total_emissions?.[key] })}
        />
      ),
    }
  }

  return {
    holder: {
      key: "holder",
      label: t("Société"),
      field: ({ form, props }) => {
        const bound = form.bind("holder")

        return (
          <Autocomplete<EntityPreview, ActionHolder>
            {...props}
            {...bound}
            defaultOptions={bound.value ? [bound.value] : undefined}
            getOptions={(query) => findEnabledEntities(query)}
            normalize={normalizeEntityPreview}
          />
        )
      },
    },

    material: materialField(),
    origin_material: materialField("origin_material"),
    previous_material: materialField("previous_material"),

    material_category: {
      key: "material_category",
      label: t("Catégorie"),
      field: ({ form, props }) => (
        <TextInput
          {...props}
          readOnly
          value={form.value.material?.category ?? ""}
        />
      ),
    },

    quantity: {
      key: "quantity",
      label: t("Quantité"),
      field: ({ form, props }) => {
        const unit =
          form.value.material?.unit ??
          form.value.inherited_fields?.previous_material?.unit
        return (
          <ActionDecimalInput
            readOnlyValue={
              unit ? formatUnitActionDecimal(form.value.quantity, unit) : "-"
            }
            {...props}
            {...form.bind("quantity")}
          />
        )
      },
    },

    site: {
      key: "site",
      label: t("Site"),
      field: ({ form, props, options }) => {
        const bound = form.bind("site")
        const siteTypes = (options as ActionSiteFieldOptions)?.siteTypes

        return (
          <Autocomplete<ActionSite, ActionSite>
            {...props}
            {...bound}
            defaultOptions={bound.value ? [bound.value] : undefined}
            getOptions={(query) => findSites(query, siteTypes)}
            normalize={normalizeActionSite}
          />
        )
      },
    },

    pos_id: {
      key: "pos_id",
      label: t("N° de POS"),
      field: ({ form, props }: ActionFieldConfig) => (
        <TextInput {...props} {...form.bind("pos_id")} />
      ),
    },

    carbure_id: {
      key: "carbure_id",
      label: t("N° d'identifiant Carbure"),
      field: ({ form, props }: ActionFieldConfig) => (
        <TextInput {...props} readOnly {...form.bind("carbure_id")} />
      ),
    },

    certificate: {
      key: "certificate",
      label: t("N° de certificat"),
      field: ({ form, props }) => (
        <TextInput
          {...props}
          value={form.value.certificate?.certificate_id ?? ""}
        />
      ),
    },

    shipping_date: {
      key: "shipping_date",
      label: t("Date d'expédition"),
      field: ({ form, props }) => (
        <DateInput {...props} {...form.bind("shipping_date")} />
      ),
    },

    supply_country: {
      key: "supply_country",
      label: t("Pays d'approvisionnement"),
      field: ({ form, props }) => {
        const bound = form.bind("supply_country")

        return (
          <AutoCompleteCountries
            {...props}
            {...bound}
            defaultOptions={bound.value ? [bound.value] : undefined}
          />
        )
      },
    },

    shipping_distance_max: {
      key: "shipping_distance_max",
      label: t("Distance de livraison"),
      field: ({ form, props }) => (
        <NumberInput
          hintText={t("En km")}
          {...props}
          {...form.bind("shipping_distance_max")}
        />
      ),
    },

    shipping_distance_range: {
      key: "shipping_distance_range",
      label: t("Distance de transport"),
      field: ({ form, props, options }) => {
        const ranges = (options as ShippingDistanceOptions | undefined)?.ranges
        const { shipping_distance_min, shipping_distance_max } = form.value

        return (
          <ShippingDistanceSelect
            {...props}
            min={shipping_distance_min}
            max={shipping_distance_max}
            ranges={ranges ?? []}
            onChange={(range) => {
              form.setField("shipping_distance_min", range.min)
              form.setField("shipping_distance_max", range.max)
            }}
          />
        )
      },
    },

    shipping_method: {
      key: "shipping_method",
      label: t("Mode de transport"),
      field: ({ form, props }) => (
        <Select
          {...props}
          {...form.bind("shipping_method")}
          variant="form"
          options={[
            { value: ActionShippingMethod.ROAD, label: t("Transport routier") },
            { value: ActionShippingMethod.PIPELINE, label: t("Pipeline") },
            { value: ActionShippingMethod.RAILROAD, label: t("Rail") },
            { value: ActionShippingMethod.SEA, label: t("Transport maritime") },
          ]}
        />
      ),
    },

    working_date: {
      key: "working_date",
      label: t("Date de référence"),
      field: ({ form, props }) => (
        <DateInput {...props} {...form.bind("working_date")} />
      ),
    },

    working_year: {
      key: "working_date",
      label: t("Année de référence"),
      field: ({ form, props }) => (
        <TextInput
          {...props}
          readOnly
          value={formatDate(form.value.working_date ?? null, "yyyy")}
        />
      ),
    },

    eec: emissionField("eec", t("EEC")),
    el: emissionField("el", t("EL")),
    ei: emissionField("ei", t("EI")),
    ep: emissionField("ep", t("EP")),
    etd: emissionField("etd", t("ETD")),
    eu: emissionField("eu", t("EU")),
    esca: emissionField("esca", t("ESCA")),
    eccs: emissionField("eccs", t("ECCS")),
    eccr: emissionField("eccr", t("ECCR")),

    total_emissions: {
      key: "total_emissions",
      label: t("Emissions"),
      field: ({ form, props }) => (
        <ActionDecimalInput
          {...props}
          readOnly
          value={form.value.total_emissions?.total ?? ""}
          readOnlyValue={formatUnitActionDecimal(
            form.value.total_emissions?.total,
            ACTION_EMISSIONS_UNIT
          )}
        />
      ),
    },
  } satisfies Record<string, ActionField>
}
