import cl from "clsx"
import { useTranslation } from "react-i18next"

import { Cell } from "common/components/table2"
import { Text } from "common/components/text"
import useEntity from "common/hooks/entity"
import { ActionColumn } from "traceability/hooks/action-columns"
import { Action, ActionStatus } from "traceability/types"
import {
  formatActionDecimal,
  formatUnitActionDecimal,
} from "traceability/utils/formatters"
import {
  isDebitQuantity,
  signedQuantityPrefix,
} from "traceability/utils/signed-quantity"

import styles from "./signed-quantity.module.css"

export function SignedQuantity({ action }: { action: Action }) {
  const entity = useEntity()
  const formatted = formatActionDecimal(action.quantity)
  const debit = isDebitQuantity(action, entity.id)
  const deleted = action.status === ActionStatus.DELETED
  const unit =
    action.material?.unit ?? action.inherited_fields?.previous_material?.unit

  if (!formatted) return <Cell text="-" />

  const amount = unit
    ? formatUnitActionDecimal(action.quantity, unit)
    : formatted

  return (
    <Cell
      text={
        <Text
          is="span"
          size="sm"
          fontWeight="semibold"
          margin={false}
          className={cl(
            styles.amount,
            debit ? styles.debit : styles.credit,
            deleted && styles.deleted
          )}
        >
          {signedQuantityPrefix(debit)}
          {amount}
        </Text>
      }
    />
  )
}

export function useSignedQuantityColumn(): ActionColumn {
  const { t } = useTranslation()

  return {
    key: "quantity",
    header: t("Quantité"),
    cell: (action) => <SignedQuantity action={action} />,
  }
}
