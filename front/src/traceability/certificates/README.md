# Certificats

Écran de certificats partagé entre les filières qui s'appuient sur les actions. Une filière importe ce dossier et garde sa route.

Aujourd'hui, le dossier expose les boutons d'acceptation et de refus. `useCertificateStatusButtons` reprend `AcceptActionButton` et `RejectActionButton` avec les phrases d'un certificat. Passer `label`, `confirmTitle`, `confirmDescription` ou `successMessage` en remplace une.

La route, les libellés, l'unité et les actions propres à une filière restent dans son module. Le dialogue de cession d'H2 reste dans `h2/pages/certificates`. Les certificats d'électricité sont un autre écran, `elec/pages/certificates`.
