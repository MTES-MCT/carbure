import { Button } from "common/components/button2"
import { Dialog } from "common/components/dialog2"
import { Trans, useTranslation } from "react-i18next"
import { Form } from "common/components/form"
import { FileInput } from "common/components/inputs2"
import { Notice } from "common/components/notice"
import { Box } from "common/components/scaffold"
import { ExcelImportErrors } from "common/molecules/excel-import-errors"
import { Text } from "common/components/text"
import useEntity from "common/hooks/entity"
import { ModeEnum } from "api-schema"
import { formatTCO2Number } from "accounting/utils/formatters"
import { useOperationsExcelImportDialog } from "./operations-excel-import-dialog.hooks"

export const OperationsExcelImportDialog = ({
  onClose,
}: {
  onClose: () => void
}) => {
  const { t } = useTranslation()
  const entity = useEntity()

  const fieldLabels = {
    lot_id: t("N° de lot"),
    volume: t("Volume"),
    operation_type: t("Type d'opération"),
    credited_entity: t("Entité créditée"),
  }

  const {
    executeImport,
    loading,
    form,
    operations,
    importErrors,
    setImportErrors,
    isValidated,
  } = useOperationsExcelImportDialog({
    onClose,
  })
  const { value } = form
  const mode = value.mode

  const handleSubmit = () => {
    setImportErrors(null)
    executeImport(value.file!, mode!)
  }

  const handleFileChange = (file: File | undefined) => {
    form.setField("file", file)
    form.setField("mode", ModeEnum.validate)
    setImportErrors(null)
  }

  const templatePath = `/api/tiruert/operations/import/template/?entity_id=${entity.id}`

  return (
    <Dialog
      header={
        <Dialog.Title>
          {t("Importer des opérations depuis un fichier Excel")}
        </Dialog.Title>
      }
      footer={
        <Button
          type="submit"
          nativeButtonProps={{ form: "operations-import-form" }}
          loading={loading}
          disabled={!value.file}
          priority={isValidated ? "primary" : "secondary"}
        >
          {!isValidated ? t("Valider le fichier") : t("Créer les opérations")}
        </Button>
      }
      onClose={onClose}
      size="large"
    >
      <Notice variant="info" icon="fr-icon-info-line">
        {t(
          "Importez un fichier Excel pour valider ou créer des opérations en masse."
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
                  linkProps={{ to: templatePath, target: "_blank" }}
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
        <Form id="operations-import-form" onSubmit={handleSubmit}>
          <FileInput
            loading={loading}
            label={t("Sélectionner le fichier Excel")}
            placeholder={
              value.file ? value.file.name : t("Choisir un fichier (*.xlsx)")
            }
            value={value.file || undefined}
            onChange={handleFileChange}
            state="info"
            stateRelatedMessage={t("Format accepté: .xlsx")}
            required
          />

          {importErrors && importErrors.validation_errors.length > 0 && (
            <ExcelImportErrors
              importErrors={importErrors}
              fieldLabels={fieldLabels}
            />
          )}

          {operations && (
            <Notice
              variant="info"
              title={t(
                "Vous êtes sur le point de créer {{count}} opération(s) :",
                {
                  count: operations.length,
                }
              )}
            >
              <div>
                <strong></strong>
                <ul>
                  {operations.map((op, idx) => (
                    <li key={idx}>
                      {[
                        op.debt_type === "VOLUME"
                          ? t("Acquittement dette volume")
                          : op.debt_type === "TCO2"
                            ? t("Acquittement dette tCO₂")
                            : op.type,
                        op.sector,
                        `${op.total_volume} L`,
                        op.avoided_emissions != null &&
                          t("{{amount}} tCO₂ évitées", {
                            amount: formatTCO2Number(op.avoided_emissions, {
                              fractionDigits: 2,
                              appendZeros: true,
                            }),
                          }),
                        op.biofuel,
                        op.customs_category,
                        op.credited_entity?.name,
                        op.debt &&
                          t("Dette du lot {{carbure_id}}", {
                            carbure_id: op.debt.lot.id,
                          }),
                        t("{{count}} lot(s)", { count: op.lot_count }),
                      ]
                        .filter(Boolean)
                        .join(" - ")}
                    </li>
                  ))}
                </ul>
              </div>
            </Notice>
          )}
        </Form>
      </Box>
    </Dialog>
  )
}
