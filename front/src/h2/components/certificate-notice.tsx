import { Trans } from "react-i18next"
import { Link } from "react-router"

import { useRoutes } from "common/hooks/routes"

const linkStyle = { color: "inherit", textDecoration: "underline" }

function pageLink(to: string) {
  return <Link to={to} style={linkStyle} />
}

// The sentence names the action, then the page where the certificate lands.
// The page name is the link.
export function useCertificateNotices() {
  const hydrogen = useRoutes().HYDROGEN()
  const certificates = `${hydrogen.BALANCE}/available`
  const sent = `${hydrogen.OPERATIONS}/sent`

  return {
    sent: (id: number, carbureId: string) => (
      <Trans
        defaults="Le certificat {{id}} a été envoyé. Il est en attente dans <Page>Envoyés</Page>."
        values={{ id: carbureId }}
        components={{ Page: pageLink(`${sent}#action/${id}`) }}
      />
    ),
    accepted: (id: number, carbureId: string) => (
      <Trans
        defaults="Le certificat {{id}} a été accepté. Il est dans vos <Page>Certificats</Page>."
        values={{ id: carbureId }}
        components={{ Page: pageLink(`${certificates}#action/${id}`) }}
      />
    ),
    cancelled: (carbureId: string) => (
      <Trans
        defaults="L'envoi du certificat {{id}} est annulé. Sa quantité est revenue dans vos <Page>Certificats</Page>."
        values={{ id: carbureId }}
        components={{ Page: pageLink(certificates) }}
      />
    ),
    refusalConfirmed: (carbureId: string) => (
      <Trans
        defaults="Le refus du certificat {{id}} est confirmé. Sa quantité est revenue dans vos <Page>Certificats</Page>."
        values={{ id: carbureId }}
        components={{ Page: pageLink(certificates) }}
      />
    ),
    refusalsConfirmed: (count: number) => (
      <Trans
        defaults="{{count}} refus sont confirmés. Leur quantité est revenue dans vos <Page>Certificats</Page>."
        values={{ count }}
        components={{ Page: pageLink(certificates) }}
      />
    ),
  }
}
