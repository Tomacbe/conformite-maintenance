from odoo.tests import TransactionCase


class CmCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.category = cls.env["maintenance.equipment.category"].create({"name": "Test extincteurs"})
        cls.checklist = cls.env["cm.checklist.template"].create(
            {
                "name": "Test portes",
                "line_ids": [
                    (0, 0, {"sequence": 1, "display_type": "line_section", "name": "Fermeture"}),
                    (0, 0, {"sequence": 2, "name": "Se ferme seule"}),
                    (0, 0, {"sequence": 3, "name": "Joints présents"}),
                    (0, 0, {"sequence": 4, "name": "Plaque lisible", "required": False}),
                ],
            }
        )
        cls.type_building = cls.env["cm.control.type"].create(
            {
                "name": "Test RGIE",
                "code": "T-RGIE",
                "target": "building",
                "periodicity": 5,
                "periodicity_unit": "year",
                "alert_days": 90,
            }
        )
        cls.type_equipment = cls.env["cm.control.type"].create(
            {
                "name": "Test extincteurs",
                "code": "T-EXT",
                "target": "equipment",
                "equipment_category_ids": [(4, cls.category.id)],
                "periodicity": 12,
                "periodicity_unit": "month",
                "alert_days": 60,
            }
        )
        cls.type_checklist = cls.env["cm.control.type"].create(
            {
                "name": "Test évacuation",
                "code": "T-EVAC",
                "target": "building",
                "periodicity": 1,
                "checklist_template_id": cls.checklist.id,
                "performed_by": "internal",
            }
        )
        cls.profile = cls.env["cm.building.profile"].create(
            {
                "name": "Test profil",
                "control_type_ids": [
                    (6, 0, [cls.type_building.id, cls.type_equipment.id, cls.type_checklist.id])
                ],
            }
        )
        cls.building = cls.env["cm.building"].create(
            {
                "name": "Bâtiment test",
                "code": "BT",
                "street": "Rue du Test 1",
                "zip": "1330",
                "city": "Rixensart",
                "profile_id": cls.profile.id,
            }
        )
        cls.equipment = cls.env["maintenance.equipment"].create(
            {
                "name": "Extincteurs RDC",
                "building_id": cls.building.id,
                "category_id": cls.category.id,
                "cm_quantity": 12,
            }
        )

    def element(self, control_type, building=None):
        building = building or self.building
        return building.element_ids.filtered(lambda e: e.control_type_id == control_type)
