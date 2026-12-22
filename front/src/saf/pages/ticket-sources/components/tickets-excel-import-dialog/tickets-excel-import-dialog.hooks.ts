import { useState } from "react"
import { useTranslation } from "react-i18next"
import { ModeEnum } from "api-schema"
import { useNotify, useNotifyError } from "common/components/notifications"
import { useMutation } from "common/hooks/async"
import useEntity from "common/hooks/entity"
import { invalidate } from "common/hooks/invalidate"
import { ImportErrorResponse } from "common/molecules/excel-import-errors"
import { importSafTicketsFromExcel } from "./api"
import { SafTicketExcelImportResponse } from "./types"

export function useTicketsExcelImportDialog(year: number, onClose: () => void) {
  const entity = useEntity()
  const { t } = useTranslation()
  const notify = useNotify()
  const notifyError = useNotifyError()
  const [file, setFile] = useState<File>()
  const [tickets, setTickets] = useState<
    SafTicketExcelImportResponse["tickets"] | null
  >(null)
  const [importErrors, setImportErrors] = useState<ImportErrorResponse | null>(
    null
  )

  const { execute, loading } = useMutation(importSafTicketsFromExcel, {
    onSuccess: (response) => {
      if (tickets === null) {
        setTickets(response.tickets)
        return
      }
      invalidate(
        "ticket-sources",
        "ticket-source-details",
        "saf-snapshot",
        "tickets"
      )
      notify(t("Les tickets SAF ont été créés avec succès."), {
        variant: "success",
      })
      onClose()
    },
    onError: (error) => {
      setTickets(null)
      try {
        const errorData = JSON.parse(error.message)
        if (errorData.validation_errors) {
          setImportErrors(errorData as ImportErrorResponse)
          return
        }
      } catch {
        // Not JSON, fall through
      }

      notifyError(
        error,
        t(
          "Erreur lors de l'import du fichier. Veuillez vérifier le format et réessayer."
        )
      )
    },
  })

  const handleFileChange = (nextFile: File | undefined) => {
    setFile(nextFile)
    setTickets(null)
    setImportErrors(null)
  }

  const handleSubmit = () => {
    if (!file || loading) return
    setImportErrors(null)
    execute(
      entity.id,
      year,
      file,
      tickets === null ? ModeEnum.validate : ModeEnum.create
    )
  }

  return {
    file,
    tickets,
    importErrors,
    loading,
    handleFileChange,
    handleSubmit,
  }
}
