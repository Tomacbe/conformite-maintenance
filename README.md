# Conformité et maintenance — dossier pompier des bâtiments pour Odoo 19

**Conformité et maintenance** tient le dossier pompier et le suivi réglementaire des bâtiments communaux : quels contrôles sont exigés, quand ils ont été faits, par qui, avec quelle preuve, et quelles remarques restent à lever. Les rapports peuvent arriver directement depuis la GED [Paperless-ngx](https://docs.paperless-ngx.com/).

Le module suit les conventions de l'[Odoo Community Association (OCA)](https://odoo-community.org) : manifeste au format OCA, documentation dans `readme/` et `README.rst`, tests, licence AGPL-3.

> **Version V0 (alpha)** — conformité seule. Les marchés publics et le budget prédictif viendront en V1 (voir la [feuille de route](#feuille-de-route)).

![Tableau de conformité](conformite_maintenance/static/description/tableau.png)

## Module

| Module | Version | Nom | Résumé |
|---|---|---|---|
| [conformite_maintenance](conformite_maintenance/) | 19.0.0.0.12 | Conformité et maintenance | Équipements, contrôles, interventions et preuves, remarques à lever, tableau de conformité, dossier pompier PDF, intégration Paperless-ngx |

Fonctionne seul (dépend uniquement de `mail` et `maintenance`, Odoo Community). Il est conçu comme un complément de [FACILITY](https://github.com/Tomacbe/facility), le service technique communal : le pont entre les deux (bâtiment ↔ # lieu, remarque → demande de travaux) viendra dans un module séparé.

## Le vocabulaire

| Terme | Ce que c'est | Exemple |
|---|---|---|
| **Équipement** | l'objet physique, dans un bâtiment | la chaudière Remeha de l'école du centre |
| **Type de contrôle** | l'obligation : périodicité, cible, check-list | Entretien chaudière (1 an) |
| **Contrôle** | un type de contrôle appliqué à un équipement ou au bâtiment | Entretien chaudière · Chaudière Remeha |
| **Intervention** | chaque passage, avec sa preuve et son résultat | entretien du 05/03/2026 + rapport PDF |
| **Remarque** | un point à lever relevé lors d'une intervention | brûleur encrassé, à lever pour le 01/04 |

## Fonctions

- **Tableau de conformité** (page d'accueil) : bâtiments × types de contrôle, état de chaque case. Colonnes, filtres et mode compact mémorisés par utilisateur ; défilement horizontal avec la colonne « Bâtiment » figée.
- **Fiche bâtiment** : photo, contrôles, équipements (contrôles et contrat en cours), remarques, documents Paperless du bâtiment ; aperçu des preuves en un clic.
- **Patrimoine** : bâtiments et équipements (app Maintenance d'Odoo, avec une quantité pour les parcs), import Excel/CSV, profils de bâtiment (documents exigés) qui créent les contrôles manquants.
- **Contrats et documents d'équipement** : contrat d'entretien (dates, prestataire), fiche technique, mode d'emploi, certificat — avec pièce jointe et aperçu.
- **Interventions** : prévues, réalisées ou proposées par Paperless ; la preuve (PDF, photo) s'affiche dans la fiche ; « valide jusqu'au » calculé et corrigeable ; l'intervention suivante est prévue automatiquement ; check-lists de points à vérifier.
- **Remarques à lever** : encodées sur l'intervention ou en lisant le rapport ; prestataire du contrôle repris ; levée avec « ce qui a été fait » et « par qui », tracée dans les discussions ; suivi et rapports PDF par prestataire ou par équipement.
- **Dossier pompier PDF** : page de garde, sommaire avec numéros de page, puis les rapports fusionnés.
- **Paperless-ngx** : webhook ou synchronisation ; contacts Odoo envoyés comme correspondants, expéditeur du rapport reconnu comme prestataire ; classement automatique (ignoré / à rattacher / rattaché) selon le bâtiment, l'équipement et le type de contrôle saisis dans Paperless ; plusieurs documents à la même date = une seule intervention ; aperçu et vignettes servis par Odoo (le jeton reste sur le serveur).
- **Recherche par cases à cocher** (bâtiments, types de contrôle, types de document, prestataires) sur les listes.
- **Contacts** : type de contact (organisme de contrôle, prestataire de maintenance, zone de secours…) et description, dans l'app Contacts d'Odoo.

## Captures d'écran

Captures prises avec les données de démonstration (documents et prestataires fictifs).

### Fiche bâtiment
![Fiche bâtiment](conformite_maintenance/static/description/fiche_batiment.png)

### Équipements, leurs contrôles et leur contrat
![Équipements](conformite_maintenance/static/description/equipements.png)

### Un contrôle, ses interventions et l'aperçu des preuves
![Contrôle](conformite_maintenance/static/description/controle.png)

### Documents Paperless à rattacher
![Paperless](conformite_maintenance/static/description/paperless.png)

### Suivi des remarques par prestataire
![Remarques](conformite_maintenance/static/description/remarques.png)

## Installation

1. Odoo 19 Community avec les applications `mail` et `maintenance`.
2. Copier le dossier `conformite_maintenance` dans un chemin de modules (`addons_path`), ou cloner ce dépôt et l'ajouter au chemin :
   ```bash
   git clone -b 19.0 https://github.com/Tomacbe/conformite-maintenance.git
   ```
3. Applications › Mettre à jour la liste › installer **Conformité et maintenance**.
4. Les rapports PDF demandent wkhtmltopdf (présent dans l'image Docker officielle `odoo:19.0`).

Avec Docker (image officielle), monter le dossier dans `/mnt/extra-addons` puis :

```bash
docker exec odoo19_web_1 sh -c 'odoo --db_host="${HOST:-db}" --db_user="${USER:-odoo}" --db_password="$PASSWORD" -d MA_BASE -i conformite_maintenance --stop-after-init --no-http'
docker restart odoo19_web_1
```

Pour une mise à jour, remplacer `-i` par `-u`.

## Configuration

Voir [readme/CONFIGURE.md](conformite_maintenance/readme/CONFIGURE.md) : droits (Consultation, Agent, Responsable), types de contrôle et périodicités, profils de bâtiment, types de contact, réglage de la page d'accueil, et mise en place de Paperless-ngx (jeton API, listes envoyées par Odoo, workflow webhook).

## Utilisation

Voir [readme/USAGE.md](conformite_maintenance/readme/USAGE.md).

## Tests

```bash
odoo -d test_cm -i conformite_maintenance --test-tags /conformite_maintenance --stop-after-init
```

## Feuille de route

Voir [readme/ROADMAP.md](conformite_maintenance/readme/ROADMAP.md) — en V1 : marchés publics (bordereau, suivi d'exécution, factures) et budget prédictif indexé ; module pont avec FACILITY.

## Licence

[AGPL-3.0](LICENSE) — © 2026 Tomacbe.
