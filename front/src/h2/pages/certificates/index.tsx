import { ActionsPage } from "traceability/components/actions-page"

import { useH2TransferCertificatesPage } from "./transfer-certificates.hooks"

const CertificatesPage = () => {
  const { page } = useH2TransferCertificatesPage()

  return <ActionsPage {...page} />
}

export default CertificatesPage
