# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models

P = "conformite_maintenance.paperless_"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    cm_paperless_enabled = fields.Boolean(
        string="Intégration Paperless-ngx", config_parameter=P + "enabled"
    )
    cm_paperless_url = fields.Char(string="Adresse de Paperless", config_parameter=P + "url")
    cm_paperless_token = fields.Char(string="Jeton API", config_parameter=P + "token")
    cm_paperless_webhook_secret = fields.Char(
        string="Secret du webhook", config_parameter=P + "webhook_secret"
    )
    cm_paperless_document_types = fields.Char(
        string="Types de document suivis",
        config_parameter=P + "document_types",
        default="Rapport de contrôle",
        help="Noms des types de document Paperless, séparés par des virgules.",
    )
    cm_paperless_field_building = fields.Char(
        string="Champ « bâtiment »", config_parameter=P + "field_building", default="Bâtiment"
    )
    cm_paperless_field_element = fields.Char(
        string="Champ « élément » (type de contrôle)", config_parameter=P + "field_element", default="Élément"
    )
    cm_paperless_field_equipment = fields.Char(
        string="Champ « équipement »", config_parameter=P + "field_equipment", default="Équipement"
    )
    cm_paperless_field_date = fields.Char(
        string="Champ « date de prestation »",
        config_parameter=P + "field_date",
        default="Date de prestation",
    )
    cm_paperless_field_valid_until = fields.Char(
        string="Champ « valide jusqu'au »",
        config_parameter=P + "field_valid_until",
        default="Valide jusqu'au",
    )
    cm_paperless_tag = fields.Char(
        string="Étiquette des rapports rattachés",
        config_parameter=P + "tag",
        default="Conformité",
    )
    cm_paperless_tag_contract = fields.Char(
        string="Étiquette des contrats",
        config_parameter=P + "tag_contract",
        default="Contrat",
        help="Document Paperless portant cette étiquette : contrat de l'équipement, pas un rapport.",
    )
    cm_paperless_tag_repair = fields.Char(
        string="Étiquette des dépannages",
        config_parameter=P + "tag_repair",
        default="Dépannage",
        help="Document Paperless portant cette étiquette : bon de dépannage de l'équipement "
        "(prestataire, bâtiment, équipement), jamais un contrôle.",
    )
    cm_paperless_tag_documentation = fields.Char(
        string="Étiquette de la documentation",
        config_parameter=P + "tag_documentation",
        default="Documentation",
        help="Document Paperless portant cette étiquette : mode d'emploi, fiche technique, "
        "certificat… de l'équipement, pas un rapport.",
    )
    cm_paperless_write_back = fields.Selection(
        [("yes", "Oui"), ("no", "Non")],
        string="Classer le document dans Paperless au rattachement",
        config_parameter=P + "write_back",
        default="yes",
        help="Quand un rapport est rattaché dans Odoo, Odoo remplit le bâtiment, l'élément (type de contrôle), "
        "la date et l'étiquette dans Paperless.",
    )
    cm_webhook_url = fields.Char(string="Adresse du webhook", compute="_compute_cm_webhook_url")
    cm_home_on_login = fields.Boolean(
        string="Ouvrir Conformité et maintenance à la connexion",
        config_parameter="conformite_maintenance.home_on_login",
        help="Les utilisateurs de l'app arrivent sur le tableau de conformité après connexion "
        "(sauf s'ils ont choisi une autre page d'accueil dans leurs préférences).",
    )

    def set_values(self):
        super().set_values()
        if self.cm_home_on_login:
            self.env["res.users"]._cm_init_home_action()

    def action_cm_home_apply_all(self):
        """Force la page d'accueil pour tous les utilisateurs de l'app."""
        users = self.env["res.users"].search([("share", "=", False)])._cm_apply_home_action(force=True)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Page d'accueil",
                "message": f"{len(users)} utilisateur(s) arriveront sur le tableau de conformité.",
                "type": "success",
            },
        }

    def _compute_cm_webhook_url(self):
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url", "")
        for settings in self:
            settings.cm_webhook_url = f"{base}/conformite/paperless/webhook"

    def action_cm_paperless_push_lists(self):
        message = self.env["cm.paperless"].cm_push_lists()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Listes envoyées à Paperless",
                "message": message,
                "type": "success",
                "sticky": True,
            },
        }

    def action_cm_paperless_sync(self):
        self.env["cm.paperless"]._cm_sync()
        return True
