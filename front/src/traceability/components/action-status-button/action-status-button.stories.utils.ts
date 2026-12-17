import { HttpResponse } from "msw"

import { http } from "common/__test__/http"
import { ActionStatus } from "traceability/types"

export const okUpdateActionStatus = http.post(
  "/traceability/actions/{id}/status/",
  ({ response }) => response(200).json({ status: ActionStatus.ACCEPTED })
)

export const failedUpdateActionStatus = http.post(
  "/traceability/actions/{id}/status/",
  ({ response }) =>
    response.untyped(
      HttpResponse.json({ detail: "Opération non autorisée." }, { status: 400 })
    )
)
