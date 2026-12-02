# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"
    # Taper le bâtiment (« maison comm ») propose ses équipements.
    _rec_names_search = ["name", "building_id.name", "serial_no"]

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

    @api.depends("name", "serial_no", "building_id.name", "cm_location")
    def _compute_display_name(self):
        """Le nom reste court (« Portes RF ») ; le bâtiment est ajouté à l'affichage :
        « Portes RF · Maison communale (sous-sol) »."""
        with_building = self.filtered("building_id")
        for equipment in with_building:
            label = f"{equipment.name or ''} · {equipment.building_id.name}"
            if equipment.cm_location:
                label = f"{label} ({equipment.cm_location})"
            equipment.display_name = label
        return super(MaintenanceEquipment, self - with_building)._compute_display_name()

    @api.model
    def _cm_strip_building_from_names(self):
        """Retire le bâtiment écrit à la fin du nom (« Portes RF · Maison communale »),
        devenu inutile puisqu'il est ajouté à l'affichage. Toutes les langues."""
        import json
        self.env.cr.execute(
            """SELECT e.id, e.name, b.name FROM maintenance_equipment e
               JOIN cm_building b ON b.id = e.building_id"""
        )
        for equipment_id, names, building_name in self.env.cr.fetchall():
            buildings = building_name.values() if isinstance(building_name, dict) else [building_name]
            buildings = [b.strip() for b in buildings if b]
            changed = False
            for lang, value in (names or {}).items():
                new = value
                for building in buildings:
                    for sep in (" · ", " - ", " – ", " — ", ", ", " / "):
                        suffix = f"{sep}{building}"
                        if new.lower().endswith(suffix.lower()) and len(new) > len(suffix):
                            new = new[: -len(suffix)].rstrip()
                if new != value:
                    names[lang] = new
                    changed = True
            if changed:
                self.env.cr.execute(
                    "UPDATE maintenance_equipment SET name = %s::jsonb WHERE id = %s",
                    (json.dumps(names), equipment_id),
                )
        self.env.invalidate_all()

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
