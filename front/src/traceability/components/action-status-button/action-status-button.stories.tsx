import type { Meta, StoryObj } from "@storybook/react-vite"
import { expect, fn, userEvent, waitFor, within } from "storybook/test"
import GLOBAL_MOCKS from "@storybook/mocks"

import { EntityContext, EntityManager } from "common/hooks/entity"
import { Action, ActionIndustry } from "traceability/types"

import { AcceptActionButton, RejectActionButton } from "./action-status-button"
import {
  failedUpdateActionStatus,
  okUpdateActionStatus,
} from "./action-status-button.stories.utils"

const action = { id: 3, industry: ActionIndustry.H2 } as Action

const writableEntity = {
  id: 7,
  canWrite: () => true,
} as EntityManager

const meta: Meta<typeof AcceptActionButton> = {
  component: AcceptActionButton,
  title: "modules/traceability/components/ActionStatusButton",
  args: {
    action,
    label: "Accepter",
    confirmTitle: "Accepter",
    confirmDescription: "Voulez-vous accepter ?",
    successMessage: "L'action a bien été acceptée.",
    onSuccess: fn(),
  },
  decorators: [
    (Story) => (
      <EntityContext.Provider value={writableEntity}>
        <Story />
      </EntityContext.Provider>
    ),
  ],
}

export default meta
type Story = StoryObj<typeof AcceptActionButton>

const statusHandlers = {
  msw: {
    handlers: [...GLOBAL_MOCKS, okUpdateActionStatus],
  },
}

export const Accept: Story = {}

export const Reject: Story = {
  args: {
    label: "Refuser",
    confirmTitle: "Refuser",
    confirmDescription: "Voulez-vous refuser ?",
    successMessage: "L'action a bien été refusée.",
  },
  render: (args) => <RejectActionButton {...args} />,
}

export const Secondary: Story = {
  args: { priority: "secondary" },
}

export const CustomIcon: Story = {
  args: { iconId: "ri-arrow-go-back-line" },
}

export const Confirm: Story = {
  args: { confirm: true },
  play: async ({ canvasElement }) => {
    await userEvent.click(
      within(canvasElement).getByRole("button", { name: "Accepter" })
    )

    await waitFor(async () => {
      await expect(
        within(document.body).getByText("Voulez-vous accepter ?")
      ).toBeTruthy()
    })
  },
}

export const Success: Story = {
  args: {
    onSuccess: fn(),
    successMessage: (current) => `Action ${current.id} acceptée.`,
  },
  parameters: statusHandlers,
  play: async ({ canvasElement, args }) => {
    await userEvent.click(
      within(canvasElement).getByRole("button", { name: "Accepter" })
    )

    await waitFor(async () => {
      await expect(
        within(document.body).getByText("Action 3 acceptée.")
      ).toBeTruthy()
    })
    await expect(args.onSuccess).toHaveBeenCalled()
  },
}

export const HttpError: Story = {
  args: { onSuccess: fn() },
  parameters: {
    msw: {
      handlers: [...GLOBAL_MOCKS, failedUpdateActionStatus],
    },
    test: { dangerouslyIgnoreUnhandledErrors: true },
  },
  play: async ({ canvasElement, args }) => {
    await userEvent.click(
      within(canvasElement).getByRole("button", { name: "Accepter" })
    )

    await waitFor(async () => {
      await expect(
        within(document.body).getByText("Opération non autorisée.")
      ).toBeTruthy()
    })
    await expect(args.onSuccess).not.toHaveBeenCalled()
  },
}
