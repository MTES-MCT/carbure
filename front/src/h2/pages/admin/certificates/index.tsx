import { useH2CertificatesPage } from "h2/pages/certificates/use-h2-certificates-page"
import { CertificatesPage } from "traceability/certificates"
import { ActionStatus, ActionType } from "traceability/types"

const AdminCertificatesPage = () => {
  const { page, columns, dataColumns, baseFilters, filters, tabs } =
    useH2CertificatesPage()
  const parties = [columns.sender, columns.recipient]

  return (
    <CertificatesPage
      {...page}
      // Pas encore de requête pour les certificats disponibles de tout le monde.
      fixedQuery={{
        type: [ActionType.VALORIZE, ActionType.TRANSFER],
        status: [ActionStatus.CREATED, ActionStatus.ACCEPTED],
      }}
      filters={[...baseFilters, filters.sender, filters.recipient]}
      tabs={[
        {
          ...tabs.available,
          columns: [columns.availableStatus, ...parties, ...dataColumns],
        },
        {
          ...tabs.history,
          columns: [columns.emptiedStatus, ...parties, ...dataColumns],
        },
      ]}
    />
  )
}

export default AdminCertificatesPage
