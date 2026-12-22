# Certificats

Écran de certificats partagé entre les filières qui s'appuient sur les actions. Une filière importe ce dossier et garde sa route, avec un segment `:tab?`.

`CertificatesPage` reprend les props d'`ActionsPage`, sans `columns`. Elle affiche deux onglets, Disponibles et Historique. La filière passe `industry` et `fixedQuery` : la requête décrit son stock, chaque onglet ajoute `quantity_available` et porte ses colonnes. Une prop remplace le défaut du même nom. Le titre, le détail et les filtres sont optionnels. Passer `tabs` remplace les deux onglets.

`useCertificatesPage` expose les colonnes, les filtres, la fiche et les onglets. `tabs.available` et `tabs.history` se placent à la main, par exemple pour en ajouter un troisième ou pour en changer les colonnes. Pour ajouter un filtre, la filière reprend `defaultFilters` et y ajoute une entrée de `filters`. `commands` configure les commandes de la page, affichées dans le tableau et le détail selon leur condition. `listTitle` et `detailTitle` restent dans `CertificatesPage`.

Aujourd'hui, le dossier expose aussi les boutons d'acceptation et de refus. `useCertificateStatusButtons` reprend `AcceptActionButton` et `RejectActionButton` avec les phrases d'un certificat. Passer `label`, `confirmTitle`, `confirmDescription` ou `successMessage` en remplace une. Ces boutons ne sont pas branchés sur la page.

Le dialogue de cession d'H2 reste dans `h2/pages/certificates`. Les certificats d'électricité sont un autre écran, `elec/pages/certificates`.
