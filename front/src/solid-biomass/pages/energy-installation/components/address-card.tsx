import { useTranslation } from "react-i18next"
import { Button } from "common/components/button2"
import { useForm } from "common/components/form2"
import { TextInput } from "common/components/inputs2"
import { Grid } from "common/components/scaffold"
import { EditableCard } from "common/molecules/editable-card/editable-card"
import { SiretPicker } from "common/molecules/siret-picker"
import { Installation, InstallationCardProps } from "../types"

export function AddressCard({
  installation,
  readOnly,
  save,
  loading,
}: InstallationCardProps) {
  const { t } = useTranslation()
  const form = useForm<Installation>(installation)
  const { value, bind, setField } = form

  return (
    <EditableCard
      title={t("Adresse du site")}
      readOnly={readOnly}
      onCancel={() => form.setValue(installation)}
    >
      {({ isEditing }) => (
        <EditableCard.Form
          onSubmit={() =>
            save({
              site_siret: value.site_siret ?? "",
              address: value.address ?? "",
              postal_code: value.postal_code ?? "",
              city: value.city ?? "",
            })
          }
        >
          <SiretPicker
            label={t("SIRET")}
            required
            readOnly={!isEditing}
            {...bind("site_siret")}
            onSelect={(company) => {
              if (company) {
                setField("address", company.registered_address)
                setField("postal_code", company.registered_zipcode)
                setField("city", company.registered_city)
              }
            }}
          />
          <TextInput
            label={t("Adresse (Numéro et rue)")}
            required
            readOnly={!isEditing}
            {...bind("address")}
          />
          <Grid cols={2} gap="lg">
            <TextInput
              label={t("Code postal")}
              required
              readOnly={!isEditing}
              {...bind("postal_code")}
            />
            <TextInput
              label={t("Commune")}
              required
              readOnly={!isEditing}
              {...bind("city")}
            />
          </Grid>
          {isEditing && (
            <Button
              type="submit"
              iconId="ri-save-line"
              asideX
              loading={loading}
            >
              {t("Sauvegarder")}
            </Button>
          )}
        </EditableCard.Form>
      )}
    </EditableCard>
  )
}
