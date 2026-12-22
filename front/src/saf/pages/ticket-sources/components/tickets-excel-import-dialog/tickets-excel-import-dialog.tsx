import { Trans, useTranslation } from "react-i18next"
import { Button } from "common/components/button2"
import { Dialog } from "common/components/dialog2"
import { Form } from "common/components/form"
import { FileInput } from "common/components/inputs2"
import { Notice } from "common/components/notice"
import Portal from "common/components/portal"
import { Box } from "common/components/scaffold"
import { Text } from "common/components/text"
import useEntity from "common/hooks/entity"
import { ExcelImportErrors } from "common/molecules/excel-import-errors"
import { formatPeriod, formatUnit } from "common/utils/formatters"
import { Unit } from "common/types"
import { getSafTicketsImportTemplateUrl } from "./api"
import { useTicketsExcelImportDialog } from "./tickets-excel-import-dialog.hooks"

export function TicketsExcelImportDialog({
  year,
  onClose,
}: {
  year: number
  onClose: () => void
}) {
  const { t } = useTranslation()
  const entity = useEntity()
  const {
    file,
    tickets,
    importErrors,
    loading,
    handleFileChange,
    handleSubmit,
  } = useTicketsExcelImportDialog(year, onClose)

  return (
    <Portal onClose={onClose}>
      <Dialog
        header={
          <Dialog.Title>
            {t("Créer des tickets SAF depuis un fichier Excel")}
          </Dialog.Title>
        }
        footer={
          <Button
            type="submit"
            nativeButtonProps={{ form: "saf-tickets-import-form" }}
            loading={loading}
            disabled={!file || tickets?.length === 0}
          >
            {tickets === null
              ? t("Valider le fichier")
              : t("Créer les tickets SAF")}
          </Button>
        }
        onClose={onClose}
        size="large"
      >
        <Notice variant="info" icon="fr-icon-info-line">
          {t(
            "Importez un fichier Excel pour créer des ticket SAF (volumes {{year}}).",
            { year }
          )}
        </Notice>
        <Box>
          <p>
            <Trans
              i18nKey="<Step>{{step}}</Step>Vous devez d'abord télécharger le template contenant vos volumes disponibles, en cliquant <TemplateLink>sur ce lien</TemplateLink>."
              values={{ step: t("1ère étape :") }}
              components={{
                Step: <Text fontWeight="bold" children="" />,
                TemplateLink: (
                  <Button
                    linkProps={{
                      to: getSafTicketsImportTemplateUrl(entity.id, year),
                      target: "_blank",
                    }}
                    customPriority="link"
                    children=""
                  />
                ),
              }}
            />
          </p>
          <p>
            <Trans
              i18nKey="<Step>{{step}}</Step>Une fois le fichier complété, vous pouvez l'uploader ci-dessous pour le valider."
              values={{ step: t("2e étape :") }}
              components={{ Step: <Text fontWeight="bold" children="" /> }}
            />
          </p>
          <p>
            {t(
              "Vous pouvez dupliquer les lignes pour répartir un volume entre plusieurs clients. Les lignes sans volume à affecter seront ignorées."
            )}
          </p>
          <Form id="saf-tickets-import-form" onSubmit={handleSubmit}>
            <FileInput
              label={t("Sélectionner le fichier Excel")}
              placeholder={file?.name ?? t("Choisir un fichier (*.xlsx)")}
              value={file}
              onChange={handleFileChange}
              accept=".xlsx"
              maxSize={10}
              disabled={loading}
              state="info"
              stateRelatedMessage={t("Format accepté: .xlsx")}
              required
            />
            {importErrors && (
              <ExcelImportErrors
                importErrors={importErrors}
                fieldLabels={{
                  ticket_source_id: t("ID du ticket source"),
                  pos_number: t("Numéro de POS"),
                  volume: t("Volume à affecter"),
                  client: t("Client"),
                  assignment_period: t("Période d'affectation"),
                  consumption_type: t("Type de consommation"),
                  shipping_method: t("Mode d'expédition"),
                  has_intermediary_depot: t("Dépôt intermédiaire"),
                  reception_airport: t("Aéroport de réception"),
                }}
              />
            )}
            {tickets && tickets.length > 0 && (
              <Notice variant="info" title={t("Tickets SAF à créer")}>
                <ul>
                  {tickets.map((ticket, index) => (
                    <li key={index}>
                      {[
                        ticket.ticket_source_id,
                        ticket.client,
                        formatUnit(ticket.volume, Unit.l),
                        formatPeriod(ticket.assignment_period),
                        ticket.reception_airport,
                      ]
                        .filter((value) => value !== null && value !== "")
                        .join(" — ")}
                    </li>
                  ))}
                </ul>
                <p>
                  {t(
                    "Aucun ticket n'a encore été créé. Confirmez pour envoyer les tickets aux clients."
                  )}
                </p>
              </Notice>
            )}
          </Form>
        </Box>
      </Dialog>
    </Portal>
  )
}
