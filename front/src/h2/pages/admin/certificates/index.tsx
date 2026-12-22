import { useH2CertificatesPage } from "h2/pages/certificates/use-h2-certificates-page"
import { CertificatesPage } from "traceability/certificates"
import { ActionStatus, ActionType } from "traceability/types"

const AdminCertificatesPage = () => {
  const page = useH2CertificatesPage()

  return (
    <CertificatesPage
      {...page}
      // Pas encore de requête pour les certificats disponibles de tout le monde.
      fixedQuery={{
        type: [ActionType.VALORIZE, ActionType.TRANSFER],
        status: [ActionStatus.CREATED, ActionStatus.ACCEPTED],
      }}
    />
  )
}

export default AdminCertificatesPage
