import { ActionsPage } from "traceability/components/actions-page"
import { useSolidBiomassLotsPage } from "./lots.hooks"

const LotsPage = () => {
  const page = useSolidBiomassLotsPage()

  return <ActionsPage {...page} />
}

export default LotsPage
