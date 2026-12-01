=========================
Conformité et maintenance
=========================

..
   !! README.rst assemblé à partir des fichiers readme/*.md.
   !! Modifier readme/*.md puis régénérer ce fichier.

.. |badge1| image:: https://img.shields.io/badge/maturity-Alpha-red.png
    :target: https://odoo-community.org/page/development-status
    :alt: Alpha
.. |badge2| image:: https://img.shields.io/badge/licence-AGPL--3-blue.png
    :target: http://www.gnu.org/licenses/agpl-3.0-standalone.html
    :alt: License: AGPL-3
.. |badge3| image:: https://img.shields.io/badge/github-Tomacbe%2Fconformite--maintenance-lightgray.png?logo=github
    :target: https://github.com/Tomacbe/conformite-maintenance
    :alt: Tomacbe/conformite-maintenance

|badge1| |badge2| |badge3|

Conformité et maintenance tient le dossier pompier et le suivi réglementaire des bâtiments
communaux : quels contrôles sont exigés, quand ils ont été faits, par qui, avec quelle preuve,
et quelles remarques restent à lever.

Le vocabulaire de l'app :

+----------------------+----------------------+----------------------+
| Terme                | Ce que c'est         | Exemple              |
+======================+======================+======================+
| **Équipement**       | l'objet physique,    | la chaudière Remeha  |
|                      | dans un bâtiment     | de l'école du centre |
+----------------------+----------------------+----------------------+
| **Type de contrôle** | l'obligation :       | Entretien chaudière  |
|                      | périodicité, cible,  | (1 an)               |
|                      | check-list           |                      |
+----------------------+----------------------+----------------------+
| **Contrôle**         | un type de contrôle  | Entretien chaudière  |
|                      | appliqué à un        | · Chaudière Remeha   |
|                      | équipement ou au     |                      |
|                      | bâtiment             |                      |
+----------------------+----------------------+----------------------+
| **Intervention**     | chaque passage, avec | entretien du         |
|                      | sa preuve et son     | 05/03/2026 + rapport |
|                      | résultat             | PDF                  |
+----------------------+----------------------+----------------------+
| **Remarque**         | un point à lever     | brûleur encrassé, à  |
|                      | relevé lors d'une    | lever pour le 01/04  |
|                      | intervention         |                      |
+----------------------+----------------------+----------------------+

Fonctions :

-  **Patrimoine** : bâtiments (avec photo) et équipements (app Maintenance d'Odoo, avec une
   quantité pour les parcs : « 24 extincteurs » = une fiche). Import depuis Excel ou CSV.
   Chaque équipement garde ses **contrats** (dates, prestataire) et ses **documents
   techniques** (fiche technique, mode d'emploi, certificat) avec pièce jointe et aperçu.
-  **Types de contrôle et profils de bâtiment** : un profil (école, salle, dépôt…) liste les
   contrôles exigés ; les contrôles manquants sont créés pour chaque bâtiment et équipement.
-  **Interventions** : prévues, réalisées ou proposées par Paperless. La preuve (PDF, photo)
   s'affiche directement dans la fiche. « Valide jusqu'au » est calculé avec la périodicité
   et reste corrigeable. L'intervention suivante est prévue automatiquement.
-  **Remarques** : encodées sur l'intervention ou en lisant le rapport dans Paperless ; le
   prestataire du contrôle est repris. Levée avec ce qui a été fait et par qui, tracée dans
   les discussions. Suivi et rapports PDF par prestataire ou par équipement.
-  **Tableau de conformité** : bâtiments × types de contrôle, état de chaque case ; colonnes,
   filtres et mode compact mémorisés par utilisateur, défilement horizontal.
-  **Fiche bâtiment** : contrôles, équipements (contrôles et contrat), remarques, documents
   Paperless du bâtiment, aperçu des preuves.
-  **Dossier pompier** : page de garde, sommaire avec numéros de page, puis les rapports
   fusionnés (ou la fiche d'intervention pour les contrôles internes).
-  **Rapport au collège** : état de conformité de tout le parc, sans les pièces
   justificatives : taux de conformité et son évolution sur le trimestre, situation par
   bâtiment, points d'attention, remarques en retard, échéances du trimestre suivant.
-  **Historique de conformité** : l'état du parc est gardé à la fin de chaque trimestre et à
   chaque rapport, par bâtiment, pour suivre l'évolution dans le temps.
-  **Paperless-ngx** : les documents classés dans Paperless (bâtiment, équipement, type de
   contrôle) arrivent dans Odoo, sont reconnus et rattachés au bon contrôle ; plusieurs
   documents à la même date forment une seule intervention. Les documents étiquetés
   « Contrat » ou « Documentation » vont dans les contrats et documents de l'équipement. Aperçu et vignettes servis par
   Odoo (le jeton Paperless reste sur le serveur).
-  **Accueil** : les utilisateurs de l'app arrivent sur le tableau de conformité.

Fonctionne sans FACILITY (dépôt `Tomacbe/facility <https://github.com/Tomacbe/facility>`__).
Le pont avec FACILITY (bâtiment ↔ # lieu, remarque → demande de travaux) viendra dans un
module séparé.

.. image:: https://raw.githubusercontent.com/Tomacbe/conformite-maintenance/19.0/conformite_maintenance/static/description/tableau.png
   :alt: Tableau de conformité

**Table des matières**

.. contents::
   :local:

Installation
============

Odoo 19 (Community). Dépend de ``mail`` et ``maintenance``. Bibliothèques Python
``openpyxl`` et ``requests`` (déjà présentes avec Odoo). Les rapports PDF et le dossier
pompier demandent wkhtmltopdf. Copier le dossier ``conformite_maintenance`` dans le chemin
des modules, mettre à jour la liste des applications et installer « Conformité et
maintenance ».

Configuration
=============

**Droits** (Réglages › Utilisateurs › Conformité et maintenance) :

-  *Consultation* : voit tout, télécharge le dossier pompier.
-  *Agent* : encode les interventions, les preuves et les remarques ; rattache les documents
   Paperless ; ajoute contrats et documents d'équipement (menu Patrimoine).
-  *Responsable* : patrimoine, paramétrage, renommage et suppression des erreurs, contacts.

**Paramétrage** (Conformité et maintenance › Configuration) :

1. *Catégories d'équipement* : vérifier ou créer les catégories (Chaudières, Extincteurs…)
   et les types de contrôle exigés pour chacune.
2. *Check-lists (points à vérifier)* : les listes de points, avec sections et notes.
3. *Types de contrôle* : pour chacun, ce qu'il vise (bâtiment ou équipement), la
   périodicité (0 = sans échéance), l'alerte, la check-list et s'il va dans le dossier
   pompier. Les types livrés sont des exemples : périodicités à confirmer avec le
   conseiller en prévention.
4. *Profils de bâtiment (documents exigés)* : les contrôles requis par type de bâtiment,
   puis « Créer les contrôles manquants ».
5. *Types de contact* : organisme de contrôle, prestataire de maintenance, zone de
   secours… Ils se choisissent sur les fiches de l'app Contacts, avec une description.
6. *Réglages › Accueil* : arrivée directe sur le tableau de conformité (activée par défaut).

**Paperless-ngx** (Configuration › Réglages, réservé aux administrateurs) :

1. Dans Paperless, créer un utilisateur dédié avec un jeton API.
2. Dans Odoo, activer l'intégration, saisir l'adresse de Paperless, le jeton et un secret,
   puis « Envoyer les listes à Paperless » : cela crée le type « Rapport de contrôle »,
   l'étiquette et les champs personnalisés « Bâtiment » et « Élément » (listes alimentées
   par Odoo), « Équipement » et « Date de prestation », ainsi que les **correspondants** :
   les contacts Odoo qui ont un type de contact (organisme de contrôle…), les prestataires
   des interventions et les sociétés des contrats. Un correspondant de même nom déjà présent
   dans Paperless est réutilisé ; le lien est gardé sur le contact.
3. Dans Paperless, créer un workflow « Document ajouté » avec une action Webhook vers
   l'adresse affichée dans les réglages (``/conformite/paperless/webhook``), en-tête
   ``X-Cm-Secret`` = le secret, corps JSON ``{"doc_url": "{doc_url}"}``. Sans webhook, la
   synchronisation passe toutes les 15 minutes.
4. Le webhook arrive sans session : la base Odoo doit pouvoir être choisie seule (une seule
   base, ou ``dbfilter``). Utiliser HTTPS.

L'expéditeur d'un rapport (correspondant Paperless, ex. l'organisme de contrôle) est reconnu
comme contact Odoo et devient le prestataire de l'intervention. Choisi à la main dans Odoo,
il est écrit dans Paperless au rattachement.

Classement automatique d'un document lu dans Paperless :

-  étiquette **Contrat** (contrat de maintenance) ou **Documentation** (mode d'emploi, fiche
   technique, certificat) → jamais d'intervention : le document devient un contrat ou un
   document de l'équipement reconnu (**Rattaché**), ou reste **À rattacher** tant que
   l'équipement n'est pas choisi. Pour un contrat, « Date de prestation » = début et
   « Valide jusqu'au » = fin. Les deux étiquettes sont créées par « Envoyer les listes à
   Paperless » et se renomment dans les réglages ;
-  aucun bâtiment ni équipement reconnu → **Ignoré** (simple document Paperless) ;
-  bâtiment ou équipement reconnu → **À rattacher** (bâtiment et équipement pré-remplis) ;
-  contrôle trouvé (type de contrôle et/ou équipement) et type de document suivi →
   intervention créée ou complétée, **Rattaché**.

**Dossier pompier** et rapports : wkhtmltopdf sur le serveur, comme tous les PDF d'Odoo.

Utilisation
===========

1. **Patrimoine › Générer le patrimoine** : télécharger le modèle Excel, le remplir (une
   ligne par équipement, ou par bâtiment seul), l'importer. Les contrôles sont créés selon
   le profil de chaque bâtiment. Ajouter la photo du bâtiment sur sa fiche.
2. **Conformité › Tableau de conformité** (page d'accueil) : vue d'ensemble. « Colonnes »
   choisit les types de contrôle affichés, « Compact » resserre les cases ; la vue est
   mémorisée. Un clic sur un bâtiment ouvre sa fiche, un clic sur une case ses contrôles.
3. **Fiche bâtiment** : onglets Contrôles, Équipements, Remarques, Paperless. « + » sur un
   contrôle enregistre une intervention : déposer le rapport ou choisir un document déjà
   importé de Paperless, choisir le résultat, noter les remarques. L'œil ouvre la preuve.
4. **Fiche d'un contrôle** : toutes les interventions et l'aperçu de chaque preuve, de la
   plus récente à la plus ancienne. Les responsables peuvent renommer le contrôle ou
   supprimer une intervention encodée par erreur.
5. **Paperless** : liste avec cases à cocher (états, bâtiments, types de document), statut
   du contrôle et intervention existante. Choisir le contrôle, corriger la date et le
   prochain contrôle, noter le résultat et les remarques du rapport, puis « Rattacher ».
   « Ignorer (non avenu) » écarte un document, même déjà rattaché. Un contrat ou une
   documentation (étiquette Paperless) se rattache à l'équipement : « Rattacher à
   l'équipement ».
6. **Remarques** : tableau par état, suivi par prestataire ou par équipement. Pour un
   rapport : cocher les remarques, Imprimer › « Remarques par prestataire » ou « par
   équipement ». « Lever » demande ce qui a été fait et par qui.
7. **Équipement › Contrats et documents** : contrat d'entretien (dates, prestataire),
   fiches techniques, mode d'emploi, avec pièce jointe et aperçu.
8. **Dossier pompier** : bouton « Télécharger le dossier pompier » sur la fiche du bâtiment.
   Chaque dossier généré est gardé dans la discussion du bâtiment.
9. **Conformité › Rapports au collège** : choisir la période (trimestre écoulé par défaut),
   écrire au besoin un message au collège, puis « Générer le rapport (PDF) ». La situation
   en fin de période est comparée à celle de la fin du trimestre précédent. Chaque PDF est
   gardé dans la discussion du rapport. **Historique de conformité** montre l'état du parc à
   chaque fin de trimestre (liste, graphique, détail par bâtiment).

Limites connues / feuille de route
==================================

-  V1 : marchés publics (bordereau de prix, prestataire par catégorie, suivi d'exécution,
   factures encodées, contrôle facturé / attendu).
-  V1 : budget prédictif indexé (% par marché, formule de révision en option, cycles
   pluriannuels, marchés à relancer, correctif, imprévus).
-  Module pont FACILITY : bâtiment ↔ # lieu, remarque → demande de travaux.
-  Paperless : champ « Équipement » en liste alimentée par Odoo (aujourd'hui texte libre) ;
   factures (type « Facture ») vers les marchés.
-  Rapport au collège : les situations passées sans clôture trimestrielle enregistrée sont
   reconstituées à partir des interventions ; les statuts forcés et « non applicable » y
   sont repris tels qu'aujourd'hui. L'historique devient exact à partir de la première
   clôture automatique.
-  Paperless : contrats et documentation rattachés à un équipement (pas encore au bâtiment
   seul).
-  Agents : ajout des contrats et documents directement depuis la fiche équipement.
-  Valider la liste des types de contrôle et leurs périodicités avec le conseiller en
   prévention et la zone de secours.

Signaler un problème
====================

Les problèmes sont suivis dans les `issues GitHub <https://github.com/Tomacbe/conformite-maintenance/issues>`_.
Merci de vérifier qu'il n'existe pas déjà avant d'en ouvrir un nouveau.

Crédits
=======

Auteurs
-------

* Commune de Rixensart

Contributeurs
-------------

-  `Tomacbe <https://github.com/Tomacbe>`__

Mainteneurs
-----------

Ce module est maintenu par `Tomacbe <https://github.com/Tomacbe>`_.
