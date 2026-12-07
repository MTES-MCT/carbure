import { useH2VolumesPage } from "h2/pages/volumes/volumes.hooks"
import { ActionsPage } from "traceability/components/actions-page"
import { useActionColumns } from "traceability/hooks/action-columns"
import { useActionFilters } from "traceability/hooks/use-action-filters"

const AdminVolumesPage = () => {
  const { page } = useH2VolumesPage()
  const columns = useActionColumns()
  const filters = useActionFilters()

  return (
    <ActionsPage
      {...page}
      columns={[columns.holder, ...page.columns]}
      filters={[filters.holder, ...page.filters]}
    />
  )
}

export default AdminVolumesPage
