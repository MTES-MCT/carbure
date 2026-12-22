import { apiTypes } from "common/services/api-fetch.types"

export type SafTicketExcelImportRequest =
  apiTypes["SafTicketExcelImportRequestRequest"]
export type SafTicketExcelImportResponse =
  apiTypes["SafTicketExcelImportResponse"]
export type SafTicketExcelImportMode = NonNullable<
  SafTicketExcelImportRequest["mode"]
>
