import { CertificatesPage } from "traceability/certificates"

import { useH2CertificatesPage } from "./use-h2-certificates-page"

const H2CertificatesPage = () => {
  const { page } = useH2CertificatesPage()

  return <CertificatesPage {...page} />
}

export default H2CertificatesPage
