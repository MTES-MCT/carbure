import { useTranslation } from "react-i18next"

export type ActionStatusActionTexts = {
  label: string
  confirmTitle: string
  confirmDescription: string
  successMessage: string
}

// Default wording for accepting or rejecting an action. A page spreads an entry
// and replaces the strings that name its own object (a certificate, a lot, …).
export function useActionStatusActions() {
  const { t } = useTranslation()

  return {
    accept: {
      label: t("Accepter"),
      confirmTitle: t("Accepter"),
      confirmDescription: t("Voulez-vous accepter ?"),
      successMessage: t("L'action a bien été acceptée."),
    },
    reject: {
      label: t("Refuser"),
      confirmTitle: t("Refuser"),
      confirmDescription: t("Voulez-vous refuser ?"),
      successMessage: t("L'action a bien été refusée."),
    },
    deleted: {
      label: t("Supprimer"),
      confirmTitle: t("Supprimer"),
      confirmDescription: t("Voulez-vous supprimer ?"),
      successMessage: t("L'action a bien été supprimée."),
    },
  } satisfies Record<string, ActionStatusActionTexts>
}
