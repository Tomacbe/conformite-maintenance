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
- **Paperless-ngx** : les documents classés dans Paperless (bâtiment, équipement, type de
  contrôle) arrivent dans Odoo, sont reconnus et rattachés au bon contrôle ; plusieurs
  documents à la même date forment une seule intervention. Aperçu et vignettes servis par
  Odoo (le jeton Paperless reste sur le serveur).
- **Accueil** : les utilisateurs de l'app arrivent sur le tableau de conformité.

Fonctionne sans FACILITY (dépôt [Tomacbe/facility](https://github.com/Tomacbe/facility)).
Le pont avec FACILITY (bâtiment ↔ # lieu, remarque → demande de travaux) viendra dans un
module séparé.
