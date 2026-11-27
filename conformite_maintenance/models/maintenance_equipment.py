# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    building_id = fields.Many2one(
        "cm.building", string="Bâtiment", index=True, tracking=True, ondelete="restrict"
    )
    cm_quantity = fields.Integer(
        string="Quantité",
        default=1,
        help="Pour un parc (ex. 24 extincteurs) : une seule fiche avec la quantité.",
    )
    cm_element_ids = fields.One2many("cm.element", "equipment_id", string="Contrôles")

    _cm_quantity_positive = models.Constraint(
        "CHECK(cm_quantity > 0)", "La quantité doit être positive."
    )

    @api.model_create_multi
    def create(self, vals_list):
        equipments = super().create(vals_list)
        if not self.env.context.get("cm_no_generate"):
            equipments.building_id.action_generate_elements()
        return equipments

    def write(self, vals):
        res = super().write(vals)
        if (
            {"building_id", "category_id"} & set(vals)
            and not self.env.context.get("cm_no_generate")
        ):
            self.building_id.action_generate_elements()
        return res


class MaintenanceEquipmentCategory(models.Model):
    _inherit = "maintenance.equipment.category"

    cm_control_type_ids = fields.Many2many(
        "cm.control.type",
        "cm_control_type_equipment_category_rel",
        "category_id",
        "control_type_id",
        string="Types de contrôle exigés",
    )
