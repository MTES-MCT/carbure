import { ActionsPage } from "traceability/components/actions-page"

import { useH2LotsPage } from "./lots.hooks"

const LotsPage = () => {
  const page = useH2LotsPage()
  return <ActionsPage {...page} />
}

export default LotsPage
