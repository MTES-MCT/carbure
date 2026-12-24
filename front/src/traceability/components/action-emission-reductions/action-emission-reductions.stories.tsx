import type { Meta, StoryObj } from "@storybook/react-vite"
import { reactRouterParameters } from "storybook-addon-remix-react-router"
import GLOBAL_MOCKS from "@storybook/mocks"

import { producer } from "common/__test__/data"
import { http } from "common/__test__/http"
import { useH2LotsPage } from "h2/pages/lots/lots.hooks"
import { useSolidBiomassLotsPage } from "solid-biomass/pages/lots/lots.hooks"
import { ActionModal } from "traceability/components/action-modal"
import {
  Action,
  ActionIndustry,
  ActionStatus,
  ActionType,
} from "traceability/types"

import { ActionEmissionReductions } from "./action-emission-reductions"

const action: Action = {
  id: 1,
  carbure_id: "C2026-SB-example",
  status: ActionStatus.ACCEPTED,
  industry: ActionIndustry.SB,
  type: ActionType.TRANSFER,
  holder: producer,
  parent: null,
  material: null,
  site: { id: 1, name: "Site de livraison" },
  certificate: null,
  supply_country: null,
  quantity: "100.000",
  quantity_available: "100.000",
  created_at: "2026-12-22T10:00:00Z",
  working_date: "2026-12-22",
  ghg_reduction_electricity: null,
  ghg_reduction_heat: null,
  inherited_fields: { previous_material: null, origin_material: null },
  total_emissions: {
    ei: "121.0000000000",
    ep: "23.0000000000",
    etd: "21.0000000000",
    eec: "2.0000000000",
    el: "0.0000000000",
    esca: "12.0000000000",
    eu: "33.0000000000",
    eccs: "42.0000000000",
    eccr: "12.0000000000",
    total: "134.0000000000",
  },
}

const meta: Meta<typeof ActionEmissionReductions> = {
  component: ActionEmissionReductions,
  title: "modules/traceability/components/ActionEmissionReductions",
  args: { action },
  decorators: [
    (Story) => (
      <div style={{ width: "100%", maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
}

export default meta
type Story = StoryObj<typeof ActionEmissionReductions>

export const Default: Story = {}

export const SelectedEmissions: Story = {
  args: { emissionFields: ["ei", "ep", "etd", "eu", "eccs"] },
}

export const ReductionsOnly: Story = {
  args: { emissionFields: ["esca", "eccs", "eccr"] },
}

export const TotalOnly: Story = {
  args: { emissionFields: [] },
}

export const DecimalValues: Story = {
  args: {
    action: {
      ...action,
      total_emissions: {
        ...action.total_emissions!,
        ei: "121.1234567890",
        esca: "0.0000000000",
        total: "146.1234567890",
      },
    },
  },
}

export const UnavailableEmissions: Story = {
  args: { action: { ...action, total_emissions: null } },
}

export const GhgReductions: Story = {
  args: {
    action: {
      ...action,
      ghg_reduction_heat: "85.29",
      ghg_reduction_electricity: "0.00",
    },
  },
}

export const HeatReduction: Story = {
  args: { action: { ...action, ghg_reduction_heat: "85.29" } },
}

export const ElectricityReduction: Story = {
  args: { action: { ...action, ghg_reduction_electricity: "0.00" } },
}

const detailParameters = {
  reactRouter: reactRouterParameters({
    location: { hash: "#action/1" },
    routing: { path: "/lots" },
  }),
  msw: {
    handlers: [
      ...GLOBAL_MOCKS,
      http.get("/traceability/actions/{id}/", ({ request, response }) =>
        response(200).json({
          ...action,
          industry:
            new URL(request.url).searchParams.get("industry") ===
            ActionIndustry.H2
              ? ActionIndustry.H2
              : ActionIndustry.SB,
        })
      ),
    ],
  },
}

export const SolidBiomassDetail: Story = {
  parameters: detailParameters,
  render: () => {
    const page = useSolidBiomassLotsPage()
    return (
      <ActionModal
        title={page.detailTitle}
        industry={page.industry}
        fieldsets={page.fieldsets ?? []}
        emissionFields={page.emissionFields}
      />
    )
  },
}

export const HydrogenDetail: Story = {
  parameters: detailParameters,
  render: () => {
    const { page } = useH2LotsPage()
    return (
      <ActionModal
        title={page.detailTitle}
        industry={page.industry}
        fieldsets={page.fieldsets ?? []}
        emissionFields={page.emissionFields}
      />
    )
  },
}
