import type { Meta, StoryObj } from "@storybook/react-vite"

import { EntityContext, EntityManager } from "common/hooks/entity"
import {
  AcceptCertificateButton,
  RejectCertificateButton,
  useCertificateStatusButtons,
} from "traceability/hooks/use-certificate-status-buttons"
import { Action, ActionIndustry } from "traceability/types"

import { AcceptActionButton, RejectActionButton } from "./action-status-button"

const action = { id: 3, industry: ActionIndustry.H2 } as Action

const writableEntity = {
  id: 7,
  canWrite: () => true,
} as EntityManager

const meta: Meta = {
  title: "modules/traceability/components/ActionStatusButton",
  decorators: [
    (Story) => (
      <EntityContext.Provider value={writableEntity}>
        <div style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
          <Story />
        </div>
      </EntityContext.Provider>
    ),
  ],
}

export default meta
type Story = StoryObj

const lotTexts = {
  confirmTitle: "Accepter le lot",
  confirmDescription: "Voulez-vous accepter ce lot ?",
  successMessage: "Le lot a bien été accepté.",
}

export const Generic: Story = {
  render: () => (
    <>
      <AcceptActionButton
        action={action}
        label="Accepter le lot"
        {...lotTexts}
      />
      <RejectActionButton
        action={action}
        label="Refuser le lot"
        priority="secondary"
        confirmTitle="Refuser le lot"
        confirmDescription="Voulez-vous refuser ce lot ?"
        successMessage="Le lot a bien été refusé."
      />
    </>
  ),
}

export const IconOnly: Story = {
  render: () => (
    <>
      <AcceptActionButton
        action={action}
        iconOnly
        label="Accepter le lot"
        {...lotTexts}
      />
      <RejectActionButton
        action={action}
        iconOnly
        priority="secondary"
        label="Refuser le lot"
        confirmTitle="Refuser le lot"
        confirmDescription="Voulez-vous refuser ce lot ?"
        successMessage="Le lot a bien été refusé."
      />
    </>
  ),
}

function CertificateButtons() {
  const { AcceptCertificateButton: Accept, RejectCertificateButton: Reject } =
    useCertificateStatusButtons()

  return (
    <>
      <Accept action={action} />
      <Reject action={action} priority="secondary" />
    </>
  )
}

export const Certificate: Story = {
  render: () => <CertificateButtons />,
}

export const CertificateConfirmation: Story = {
  render: () => <AcceptCertificateButton action={action} confirm />,
}

export const ReplacedLabel: Story = {
  render: () => (
    <RejectCertificateButton action={action} label="Valider le refus" />
  ),
}
