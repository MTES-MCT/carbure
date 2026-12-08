import { findCountries } from "common/api"
import { Certificate, Country, EntityType } from "common/types"
import {
  getEntityTypeLabel,
  normalizeCertificate,
  normalizeCountry,
} from "common/utils/normalizers"
import { Autocomplete } from "common/components/autocomplete2"
import { useForm, Form } from "common/components/form2"
import { TextArea, TextInput } from "common/components/inputs2"
import {
  CompanyRegistrationFormValue,
  SearchCompanyPreview,
} from "companies/types"
import { useTranslation } from "react-i18next"
import { getCertificates } from "settings/api/certificates"
import { Grid } from "common/components/scaffold"
import { useMemo } from "react"
import { hasCertificate, hasInstallation } from "companies/utils"
import { SiretPicker } from "common/molecules/siret-picker"

interface CompanyFormProps {
  onSubmitForm: (formEntity: CompanyRegistrationFormValue | undefined) => void
  company?: SearchCompanyPreview
  isForeignCompany?: boolean
  formId?: string
}

// ALLOWED_ENTITY_TYPES is used to filter the entity types that can be selected in the company form. It excludes certain entity types that are not relevant for the form.
const ALLOWED_ENTITY_TYPES = [
  EntityType.Producer,
  EntityType.Airline,
  EntityType.CPO,
  EntityType.Operator,
  EntityType.Trader,
  EntityType.Auditor,
  EntityType.PowerOrHeatProducer,
  EntityType.HRS,
  EntityType.Producteur_de_biom_thane,
  EntityType.SolidBiomassEnergyProducer,
]

export const CompanyForm = ({
  onSubmitForm,
  company,
  isForeignCompany = false,
  formId = "add-company",
}: CompanyFormProps) => {
  const { t } = useTranslation()
  const companyForm = useCompanyForm(company)

  const entityTypes = useMemo(
    () =>
      ALLOWED_ENTITY_TYPES.map((type) => ({
        value: type,
        label: getEntityTypeLabel(type),
      })),
    []
  )

  return (
    <Form form={companyForm} id={formId} onSubmit={onSubmitForm}>
      {!isForeignCompany && (
        <TextInput
          required
          label={t("N° d'enregistrement de la société (SIREN)")}
          {...companyForm.bind("registration_id")}
          disabled
        />
      )}
      <Grid cols={2}>
        <TextInput
          required
          label={t("Nom de la société (visible dans carbure)")}
          {...companyForm.bind("name")}
        />
        <TextInput
          required
          label={t("Nom légal")}
          {...companyForm.bind("legal_name")}
        />
      </Grid>

      <TextInput
        required
        label={t("Adresse de la société (Numéro et rue)")}
        {...companyForm.bind("registered_address")}
      />
      <Grid cols={2}>
        <TextInput
          required
          label={t("Ville")}
          {...companyForm.bind("registered_city")}
        />
        <TextInput
          required
          label={t("Code postal")}
          {...companyForm.bind("registered_zipcode")}
        />
      </Grid>

      {isForeignCompany ? (
        <Autocomplete
          label={t("Pays")}
          placeholder={t("Rechercher un pays...")}
          getOptions={(query) => findCountries(query, { exclude_france: true })}
          normalize={normalizeCountry}
          {...companyForm.bind("registered_country")}
          required
        />
      ) : (
        <TextInput label={t("Pays")} value="France" disabled />
      )}

      <Grid cols={2}>
        <TextInput
          required
          label={t("Contact principal")}
          placeholder="Jean-Pierre Champollion"
          {...companyForm.bind("sustainability_officer")}
        />
        <TextInput
          required
          type="email"
          label={t("Email du contact principal")}
          {...companyForm.bind("sustainability_officer_email")}
        />
      </Grid>
      <TextInput
        required
        type="tel"
        pattern="^\+[0-9]{1,3}\s?[0-9]{6,14}$"
        label={t(
          "N° téléphone contact principal (commence par +33 pour la France)"
        )}
        placeholder="exemple : +33612345678"
        {...companyForm.bind("sustainability_officer_phone_number")}
      />

      <Autocomplete
        required
        label={t("Type d'activité")}
        placeholder={t("Précisez le type d'activité")}
        {...companyForm.bind("entity_type")}
        options={entityTypes}
      />
      {hasInstallation(companyForm.value) && (
        <SiretPicker
          required
          label={t("SIRET de l'installation")}
          onSelect={() => {}}
          {...companyForm.bind("site_siret")}
        />
      )}
      {hasCertificate(companyForm.value) && (
        <Autocomplete
          label={t("Certificat (schéma volontaire ou national)")}
          normalize={normalizeCertificate}
          getOptions={(query) =>
            getCertificates(query).then((res) => res.data ?? [])
          }
          {...companyForm.bind("certificate")}
          required={companyForm.value?.entity_type === EntityType.Trader}
        />
      )}
      <TextArea
        required
        label={t("Description de l'activité")}
        maxLength={5000}
        {...companyForm.bind("activity_description")}
      />
      <Grid cols={2}>
        <TextInput
          placeholder="https://www.example.com"
          type="url"
          label={t("Site web (commençant par https://)")}
          {...companyForm.bind("website")}
        />

        <TextInput
          label={t("Numéro de TVA")}
          {...companyForm.bind("vat_number")}
        />
      </Grid>
    </Form>
  )
}

const useCompanyForm = (prefetchedCompany?: SearchCompanyPreview) => {
  return useForm({
    activity_description: undefined as string | undefined,
    certificate: undefined as Certificate | undefined,
    entity_type: undefined as EntityType | undefined,
    site_siret: undefined as string | undefined,
    legal_name: prefetchedCompany?.legal_name || prefetchedCompany?.name,
    name: prefetchedCompany?.name || prefetchedCompany?.legal_name,
    registered_address: prefetchedCompany?.registered_address as
      | string
      | undefined,
    registered_city: prefetchedCompany?.registered_city as string | undefined,
    registered_country: prefetchedCompany?.registered_country as
      | Country
      | undefined,
    registered_zipcode: prefetchedCompany?.registered_zipcode as
      | string
      | undefined,
    registration_id: prefetchedCompany?.registration_id as string | undefined,
    sustainability_officer_email: undefined as string | undefined,
    sustainability_officer_phone_number: undefined as string | undefined,
    sustainability_officer: undefined as string | undefined,
    website: undefined as string | undefined,
    vat_number: undefined as string | undefined,
  } as CompanyRegistrationFormValue)
}
