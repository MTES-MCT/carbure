import { Badge } from "@codegouvfr/react-dsfr/Badge"
import { useTranslation } from "react-i18next"

import { Row } from "common/components/scaffold"
import { RetireCertificateButton } from "h2/components/retire-certificate-dialog"
import { TransferCertificateButton } from "h2/components/transfer-certificate-dialog"
import { ActionColumn } from "traceability/hooks/action-columns"
import { Action } from "traceability/types"

export function useBalanceColumns() {
  const { t } = useTranslation()

  const consumedStatus = {
    header: t("Statut"),
    cell: () => <Badge severity="success">{t("Consommé")}</Badge>,
  } satisfies ActionColumn

  const actionsColumn = {
    header: t("Actions"),
    cell: (action: Action) => (
      <Row gap="sm">
        <TransferCertificateButton action={action} />
        <RetireCertificateButton action={action} />
      </Row>
    ),
  } satisfies ActionColumn

  return { consumedStatus, actionsColumn }
}
