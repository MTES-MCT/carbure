import { useTranslation } from "react-i18next"

import { Alert } from "common/components/alert2"

type RejectedCertificatesNoticeProps = {
  count: number
}

export const RejectedCertificatesNotice = ({
  count,
}: RejectedCertificatesNoticeProps) => {
  const { t } = useTranslation()

  return (
    <Alert
      severity="info"
      description={t(
        "Vous avez {{count}} certificats refusés, vous devez confirmer le refus pour être recrédité.",
        { count }
      )}
      small
    />
  )
}
