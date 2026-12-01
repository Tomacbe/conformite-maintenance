Conformité et maintenance tient le dossier pompier et le suivi réglementaire des bâtiments
communaux : quels contrôles sont exigés, quand ils ont été faits, par qui, avec quelle preuve,
et quelles remarques restent à lever.

Le vocabulaire de l'app :

| Terme | Ce que c'est | Exemple |
|---|---|---|
| **Équipement** | l'objet physique, dans un bâtiment | la chaudière Remeha de l'école du centre |
| **Type de contrôle** | l'obligation : périodicité, cible, check-list | Entretien chaudière (1 an) |
| **Contrôle** | un type de contrôle appliqué à un équipement ou au bâtiment | Entretien chaudière · Chaudière Remeha |
| **Intervention** | chaque passage, avec sa preuve et son résultat | entretien du 05/03/2026 + rapport PDF |
| **Remarque** | un point à lever relevé lors d'une intervention | brûleur encrassé, à lever pour le 01/04 |

Fonctions :

- **Patrimoine** : bâtiments (avec photo) et équipements (app Maintenance d'Odoo, avec une
  quantité pour les parcs : « 24 extincteurs » = une fiche). Import depuis Excel ou CSV.
  Chaque équipement garde ses **contrats** (dates, prestataire) et ses **documents
  techniques** (fiche technique, mode d'emploi, certificat) avec pièce jointe et aperçu.
- **Types de contrôle et profils de bâtiment** : un profil (école, salle, dépôt…) liste les
  contrôles exigés ; les contrôles manquants sont créés pour chaque bâtiment et équipement.
- **Interventions** : prévues, réalisées ou proposées par Paperless. La preuve (PDF, photo)
  s'affiche directement dans la fiche. « Valide jusqu'au » est calculé avec la périodicité
  et reste corrigeable. L'intervention suivante est prévue automatiquement.
- **Remarques** : encodées sur l'intervention ou en lisant le rapport dans Paperless ; le
  prestataire du contrôle est repris. Levée avec ce qui a été fait et par qui, tracée dans
  les discussions. Suivi et rapports PDF par prestataire ou par équipement.
- **Tableau de conformité** : bâtiments × types de contrôle, état de chaque case ; colonnes,
  filtres et mode compact mémorisés par utilisateur, défilement horizontal.
- **Fiche bâtiment** : contrôles, équipements (contrôles et contrat), remarques, documents
  Paperless du bâtiment, aperçu des preuves.
- **Dossier pompier** : page de garde, sommaire avec numéros de page, puis les rapports
  fusionnés (ou la fiche d'intervention pour les contrôles internes).
- **Rapport au collège** : état de conformité de tout le parc, sans les pièces
  justificatives : taux de conformité et son évolution sur le trimestre, situation par
  bâtiment, points d'attention, remarques en retard, échéances du trimestre suivant.
- **Historique de conformité** : l'état du parc est gardé à la fin de chaque trimestre et à
  chaque rapport, par bâtiment, pour suivre l'évolution dans le temps.
- **Paperless-ngx** : les documents classés dans Paperless (bâtiment, équipement, type de
  contrôle) arrivent dans Odoo, sont reconnus et rattachés au bon contrôle ; plusieurs
  documents à la même date forment une seule intervention. Les documents étiquetés
  « Contrat » ou « Documentation » vont dans les contrats et documents de l'équipement. Aperçu et vignettes servis par
  Odoo (le jeton Paperless reste sur le serveur).
- **Accueil** : les utilisateurs de l'app arrivent sur le tableau de conformité.
- **Maintenance** (menu déroulant) :
  - **Dépannages** : demandes de maintenance correctives natives (app Maintenance) sur un
    équipement, avec prestataire, contrat, prise en charge, pièces et coûts, article budgétaire,
    dépense engagée ou facturée, bon d'intervention. Un dépannage est compté et chiffré sur
    l'équipement mais **ne vaut pas attestation de conformité**. Depuis Paperless : étiquette
    « Dépannage » (même reconnaissance prestataire / bâtiment / équipement que les contrôles).
  - **Contrats de maintenance** : un contrat couvre plusieurs équipements ; période,
    reconduction tacite, préavis de résiliation avec alerte, montant annuel, article budgétaire.
    Les anciens « contrats » d'équipement sont repris automatiquement (19.0.0.1.0).
  - **Suivi budgétaire** : un article budgétaire = un compte analytique (module de base
    `analytic`, plan « Articles budgétaires »). Budget initial, MB1, MB2 importés depuis Excel ;
    consommation par les contrats et les dépannages ; projection au 31/12 et dépassements.
  - **Lignes téléphoniques** : numéro, type, opérateur, SIM, n° client, équipements raccordés ;
    liste des équipements qui exigent une ligne et n'en ont pas.
- **Fiche équipement** : indicateurs et onglets (contrôles, dépannages, ligne), et à droite les
  infos de l'équipement, le contrat et le prestataire, les modes d'emploi, le **mémo technique**
  (codes installateur, procédures : groupe « Infrastructure » seulement) et les références de
  pièces pour les commandes.

Fonctionne sans FACILITY (dépôt [Tomacbe/facility](https://github.com/Tomacbe/facility)).
Le pont avec FACILITY (bâtiment ↔ # lieu, remarque → demande de travaux) viendra dans un
module séparé.
