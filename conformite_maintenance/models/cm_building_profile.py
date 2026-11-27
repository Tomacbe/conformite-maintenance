# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class CmBuildingProfile(models.Model):
    """Check-list « documents exigés » : les contrôles requis pour un type de bâtiment."""

    _name = "cm.building.profile"
    _description = "Profil de bâtiment (documents exigés)"
    _order = "sequence, name"

    name = fields.Char(string="Profil", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    control_type_ids = fields.Many2many(
        "cm.control.type",
        "cm_building_profile_control_type_rel",
        "profile_id",
        "control_type_id",
        string="Contrôles exigés",
        help="Contrôles du bâtiment créés d'office ; contrôles d'équipement créés "
        "dès qu'un équipement de la catégorie existe dans le bâtiment.",
    )
    note = fields.Text()
    building_ids = fields.One2many("cm.building", "profile_id", string="Bâtiments")
    building_count = fields.Integer(compute="_compute_building_count", string="Nombre de bâtiments")

    @api.depends("building_ids")
    def _compute_building_count(self):
        for profile in self:
            profile.building_count = len(profile.building_ids)

    def action_generate_elements(self):
        created = self.building_ids.action_generate_elements()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Contrôles manquants",
                "message": f"{len(created)} contrôle(s) créé(s) dans {len(self.building_ids)} bâtiment(s).",
                "type": "success" if created else "info",
            },
        }
        return True
