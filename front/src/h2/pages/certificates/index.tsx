import { CertificatesPage } from "traceability/certificates"

import { useH2CertificatesPage } from "./certificates.hooks"

const H2CertificatesPage = () => {
  const page = useH2CertificatesPage()
  return <CertificatesPage {...page} />
}

export default H2CertificatesPage
