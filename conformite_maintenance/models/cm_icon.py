# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Icônes façon Home Assistant (Material Design Icons) et état de conformité des équipements.

L'icône vient de la catégorie ; un équipement peut avoir sa propre icône (exception).
Le nom stocké est celui de l'icône MDI sans le préfixe « mdi- » (ex. « fire-extinguisher »).
"""
from odoo import api, fields, models

from .cm_building import STATE_SELECTION, STATE_SEVERITY

DEFAULT_ICON = "tools"
BUILDING_ICON = "office-building"

# Icônes des catégories livrées avec l'app (xmlid → icône)
CATEGORY_ICONS = {
    "category_extinguisher": "fire-extinguisher",
    "category_hose_reel": "fire-hydrant",
    "category_fire_detection": "smoke-detector-variant",
    "category_emergency_lighting": "exit-run",
    "category_fire_door": "door-closed",
    "category_lift": "elevator-passenger",
    "category_boiler": "water-boiler",
    "category_intrusion": "shield-home",
}


class MaintenanceEquipmentCategory(models.Model):
    _inherit = "maintenance.equipment.category"

    cm_icon = fields.Char(
        string="Icône", default=DEFAULT_ICON,
        help="Icône des équipements de cette catégorie (bibliothèque Material Design Icons, "
        "comme Home Assistant).",
    )

    @api.model
    def _cm_set_default_icons(self):
        """Donne leur icône aux catégories de l'app qui n'en ont pas encore choisi."""
        for xmlid, icon in CATEGORY_ICONS.items():
            category = self.env.ref(f"conformite_maintenance.{xmlid}", raise_if_not_found=False)
            if category and category.cm_icon in (False, "", DEFAULT_ICON):
                category.cm_icon = icon


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    cm_icon_custom = fields.Char(
        string="Icône propre",
        help="Laisser vide pour utiliser l'icône de la catégorie.",
    )
    cm_icon = fields.Char(string="Icône", compute="_compute_cm_icon")
    cm_state = fields.Selection(
        STATE_SELECTION + [("none", "Aucun contrôle")],
        string="Conformité", compute="_compute_cm_state",
        help="L'état le plus mauvais de ses contrôles.",
    )

    @api.depends("cm_icon_custom", "category_id.cm_icon")
    def _compute_cm_icon(self):
        for equipment in self:
            equipment.cm_icon = (
                equipment.cm_icon_custom or equipment.category_id.cm_icon or DEFAULT_ICON
            )

    @api.depends("cm_element_ids.state")
    def _compute_cm_state(self):
        for equipment in self:
            states = [s for s in equipment.cm_element_ids.mapped("state") if s]
            equipment.cm_state = (
                max(states, key=lambda s: STATE_SEVERITY.get(s, 0)) if states else "none"
            )


class CmElement(models.Model):
    _inherit = "cm.element"

    cm_icon = fields.Char(string="Icône", compute="_compute_cm_icon")

    @api.depends("equipment_id.cm_icon")
    def _compute_cm_icon(self):
        for element in self:
            element.cm_icon = element.equipment_id.cm_icon or BUILDING_ICON


class CmControl(models.Model):
    _inherit = "cm.control"

    cm_icon = fields.Char(string="Icône", compute="_compute_cm_icon")

    @api.depends("element_id.cm_icon")
    def _compute_cm_icon(self):
        for control in self:
            control.cm_icon = control.element_id.cm_icon or BUILDING_ICON


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"

    cm_icon = fields.Char(string="Icône", compute="_compute_cm_icon")

    @api.depends("equipment_id.cm_icon")
    def _compute_cm_icon(self):
        for request in self:
            request.cm_icon = request.equipment_id.cm_icon or DEFAULT_ICON
