import { Action } from "traceability/types"

// Ready for the consumption certificate. The type is not created on this branch.
const CONSUMPTION = "RETIRE"

// A debit leaves my stock: the line goes to someone else, or it stays with me
// and consumes a certificate. Every other line I hold is a credit.
export function isDebitQuantity(action: Action, entityId: number) {
  const holderId = action.holder.id
  const parentHolderId = action.parent?.holder?.id

  if (parentHolderId === entityId && holderId !== entityId) return true

  return (
    (action.type as string) === CONSUMPTION &&
    holderId === entityId &&
    parentHolderId === entityId
  )
}

export function isCreditQuantity(action: Action, entityId: number) {
  return action.holder.id === entityId && !isDebitQuantity(action, entityId)
}

export function signedQuantityPrefix(debit: boolean) {
  return debit ? "-" : "+"
}
