import { api, getDownloadUrl } from "common/services/api-fetch"
import { SafTicketExcelImportMode } from "./types"

export const getSafTicketsImportTemplateUrl = (
  entity_id: number,
  year: number
) =>
  getDownloadUrl("/saf/ticket-sources/import/template/", {
    entity_id,
    year,
  })

export async function importSafTicketsFromExcel(
  entity_id: number,
  year: number,
  file: File,
  mode: SafTicketExcelImportMode
) {
  const { data } = await api.POST("/saf/ticket-sources/import/", {
    params: { query: { entity_id, year } },
    body: { file, mode },
  })
  if (!data) throw new Error("Missing SAF ticket import response")
  return data
}
