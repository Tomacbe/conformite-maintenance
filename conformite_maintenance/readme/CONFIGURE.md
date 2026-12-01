**Droits** (Réglages › Utilisateurs › Conformité et maintenance) :

- *Consultation* : voit tout, télécharge le dossier pompier.
- *Agent* : encode les interventions, les preuves et les remarques ; rattache les documents
  Paperless ; ajoute contrats et documents d'équipement (menu Patrimoine).
- *Responsable* : patrimoine, paramétrage, renommage et suppression des erreurs, contacts.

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
   l'adresse affichée dans les réglages (`/conformite/paperless/webhook`), en-tête
   `X-Cm-Secret` = le secret, corps JSON `{"doc_url": "{doc_url}"}`. Sans webhook, la
   synchronisation passe toutes les 15 minutes.
4. Le webhook arrive sans session : la base Odoo doit pouvoir être choisie seule (une seule
   base, ou `dbfilter`). Utiliser HTTPS.

L'expéditeur d'un rapport (correspondant Paperless, ex. l'organisme de contrôle) est reconnu
comme contact Odoo et devient le prestataire de l'intervention. Choisi à la main dans Odoo,
il est écrit dans Paperless au rattachement.

Classement automatique d'un document lu dans Paperless :

- étiquette **Contrat** (contrat de maintenance) ou **Documentation** (mode d'emploi, fiche
  technique, certificat) → jamais d'intervention : le document devient un contrat ou un
  document de l'équipement reconnu (**Rattaché**), ou reste **À rattacher** tant que
  l'équipement n'est pas choisi. Pour un contrat, « Date de prestation » = début et
  « Valide jusqu'au » = fin. Les deux étiquettes sont créées par « Envoyer les listes à
  Paperless » et se renomment dans les réglages ;
- aucun bâtiment ni équipement reconnu → **Ignoré** (simple document Paperless) ;
- bâtiment ou équipement reconnu → **À rattacher** (bâtiment et équipement pré-remplis) ;
- contrôle trouvé (type de contrôle et/ou équipement) et type de document suivi →
  intervention créée ou complétée, **Rattaché**.

**Dossier pompier** et rapports : wkhtmltopdf sur le serveur, comme tous les PDF d'Odoo.
