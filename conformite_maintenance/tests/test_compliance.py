from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CmCommon


@tagged("post_install", "-at_install")
class TestCompliance(CmCommon):
    def test_elements_generated_from_profile_and_equipment(self):
        types = self.building.element_ids.mapped("control_type_id")
        self.assertEqual(types, self.type_building | self.type_equipment | self.type_checklist)
        equipment_element = self.element(self.type_equipment)
        self.assertEqual(equipment_element.equipment_id, self.equipment)
        self.assertEqual(equipment_element.quantity, 12)
        self.assertFalse(self.element(self.type_building).equipment_id)
        # Relancer la génération ne crée pas de doublon.
        self.assertFalse(self.building.action_generate_elements())
        # Un nouvel équipement de la catégorie reçoit son élément.
        second = self.env["maintenance.equipment"].create(
            {"name": "Extincteurs étage", "building_id": self.building.id, "category_id": self.category.id}
        )
        self.assertEqual(len(second.cm_element_ids), 1)

    def test_building_without_profile_gets_all_types(self):
        building = self.env["cm.building"].create({"name": "Sans profil"})
        building_types = self.env["cm.control.type"].search([("target", "=", "building")])
        self.assertEqual(
            building.element_ids.mapped("control_type_id"), building_types
        )

    def test_duplicate_element_refused(self):
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env["cm.element"].create(
                {"building_id": self.building.id, "control_type_id": self.type_building.id}
            )

    def test_element_target_checked(self):
        with self.assertRaises(ValidationError):
            self.env["cm.element"].create(
                {"building_id": self.building.id, "control_type_id": self.type_equipment.id}
            )

    def test_states_follow_last_control(self):
        element = self.element(self.type_equipment)
        self.assertEqual(element.state, "missing")
        today = fields.Date.context_today(element)
        control = self.env["cm.control"].create(
            {"element_id": element.id, "date": today - relativedelta(months=6)}
        )
        self.assertEqual(control.valid_until, today + relativedelta(months=6))
        self.assertEqual(element.state, "missing", "Un contrôle prévu ne prouve rien.")
        control.action_done()
        self.assertEqual(control.result, "ok")
        self.assertEqual(element.state, "valid")
        self.assertEqual(element.valid_until, control.valid_until)
        # Le contrôle suivant est prévu à la fin de validité.
        planned = element.control_ids.filtered(lambda c: c.state == "planned")
        self.assertEqual(planned.date, control.valid_until)

        old = self.env["cm.control"].create(
            {"element_id": element.id, "date": today - relativedelta(months=11, days=15)}
        )
        old.action_done()
        self.assertEqual(element.last_control_id, control, "Le plus récent fait foi.")

        old.state = "cancel"
        # La validité vient du modèle (12 mois) : on joue sur la date du contrôle.
        control.date = today - relativedelta(months=12) + timedelta(days=10)
        self.assertEqual(control.valid_until, today + timedelta(days=10))
        self.assertEqual(element.state, "soon")
        control.date = today - relativedelta(months=12) - timedelta(days=1)
        self.assertEqual(element.state, "expired")
        control.result = "ko"
        self.assertEqual(element.state, "ko")

    def test_manual_states(self):
        element = self.element(self.type_equipment)
        element.cm_set_state("valid", "Rapport papier vu sur place")
        self.assertEqual(element.state, "valid")
        self.assertEqual(element.manual_note, "Rapport papier vu sur place")
        element.cm_set_state("na", "Plus d'extincteurs")
        self.assertEqual(element.state, "na")
        element.cm_set_state("auto")
        self.assertEqual(element.state, "missing")
        # Le statut d'un contrôle peut aussi être changé à la main.
        control = self.env["cm.control"].create({"element_id": element.id})
        control.write({"state": "done"})
        self.assertEqual(control.result, "ok")
        self.assertEqual(element.last_control_id, control)
        self.assertTrue(element.control_ids.filtered(lambda c: c.state == "planned"))

    def test_not_applicable_needs_reason(self):
        element = self.element(self.type_building)
        with self.assertRaises(ValidationError):
            element.not_applicable = True
        element.write({"not_applicable": True, "na_reason": "Pas d'installation."})
        self.assertEqual(element.state, "na")

    def test_building_conformity(self):
        today = fields.Date.context_today(self.building)
        self.assertEqual(self.building.conformity_rate, 0)
        self.assertEqual(self.building.conformity_state, "missing")
        for control_type in (self.type_building, self.type_equipment):
            control = self.env["cm.control"].create(
                {"element_id": self.element(control_type).id, "date": today}
            )
            control.action_done()
        self.element(self.type_checklist).write({"not_applicable": True, "na_reason": "Test"})
        self.assertEqual(self.building.conformity_rate, 100)
        self.assertEqual(self.building.conformity_state, "valid")

    def test_checklist_copied_and_noks_become_remarks(self):
        element = self.element(self.type_checklist)
        control = self.env["cm.control"].create({"element_id": element.id})
        points = control.checklist_line_ids.filtered(lambda line: not line.display_type)
        self.assertEqual(len(control.checklist_line_ids), 4)
        self.assertEqual(control.checklist_progress, "0 / 3")
        with self.assertRaises(UserError):
            control.action_done()
        points[0].answer = "ok"
        points[1].write({"answer": "nok", "comment": "Joint arraché porte B"})
        control.action_done()
        self.assertEqual(control.state, "done")
        self.assertEqual(control.result, "remarks")
        self.assertEqual(len(control.remark_ids), 1)
        self.assertEqual(control.remark_ids.name, "Joints présents")
        self.assertEqual(points[1].remark_id, control.remark_ids)
        self.assertEqual(element.open_remark_count, 1)

    def test_remark_lift_requires_wizard(self):
        element = self.element(self.type_building)
        remark = self.env["cm.remark"].create({"name": "Couloir encombré", "element_id": element.id})
        with self.assertRaises(UserError):
            remark.state = "lifted"
        wizard = self.env["cm.remark.lift"].create(
            {"remark_ids": [(6, 0, remark.ids)], "note": "Couloir dégagé, photo jointe."}
        )
        wizard.action_confirm()
        self.assertEqual(remark.state, "lifted")
        self.assertTrue(remark.lifted_date)
        remark.action_reopen()
        self.assertEqual(remark.state, "todo")

    def test_remark_late(self):
        element = self.element(self.type_building)
        remark = self.env["cm.remark"].create(
            {"name": "Tard", "element_id": element.id, "deadline": date(2000, 1, 1)}
        )
        self.assertTrue(remark.is_late)
        self.assertIn(remark, self.env["cm.remark"].search([("is_late", "=", True)]))

    def test_matrix_data(self):
        element = self.element(self.type_building)
        self.env["cm.control"].create({"element_id": element.id}).action_done()
        data = self.env["cm.building"].cm_get_matrix([("id", "=", self.building.id)])
        self.assertEqual(data["building_count"], 1)
        row = data["rows"][0]
        cells = {cell["type_id"]: cell for cell in row["cells"]}
        self.assertEqual(cells[self.type_building.id]["state"], "valid")
        self.assertEqual(cells[self.type_building.id]["label"], "OK")
        self.assertEqual(cells[self.type_equipment.id]["state"], "missing")

    def test_cron_update_states(self):
        element = self.element(self.type_equipment)
        today = fields.Date.context_today(element)
        control = self.env["cm.control"].create({"element_id": element.id, "date": today})
        control.action_done()
        self.assertEqual(element.state, "valid")
        # Simule le temps qui passe : la validité arrive à échéance.
        self.env.cr.execute(
            "UPDATE cm_element SET valid_until = %s WHERE id = %s", (today + timedelta(days=5), element.id)
        )
        self.env.invalidate_all()
        self.env["cm.element"]._cron_update_states()
        self.assertEqual(element.state, "soon")
        self.assertTrue(element.activity_ids)

    def test_page_data(self):
        """Données des écrans repris de la maquette."""
        element = self.element(self.type_checklist)
        self.env["cm.remark"].create({"name": "Couloir", "element_id": element.id, "priority": "1"})
        sheet = self.env["cm.building"].cm_get_sheet(self.building.id)
        self.assertEqual(sheet["name"], "Bâtiment test")
        self.assertEqual(len(sheet["rows"]), 3)
        self.assertEqual(sheet["remarks"][0]["name"], "Couloir")
        self.assertTrue(sheet["remarks"][0]["major"])
        patrimoine = self.env["cm.building"].cm_get_patrimoine()
        group = [g for g in patrimoine["groups"] if g["title"] == "Test extincteurs"][0]
        self.assertEqual(group["items"][0]["quantity"], 12)
        board = self.env["cm.remark"].cm_get_board(self.building.id)
        self.assertEqual([c["key"] for c in board["columns"]], ["todo", "planned", "in_progress", "lifted"])
        remark = self.building.remark_ids
        self.assertFalse(remark.cm_move("in_progress"))
        self.assertEqual(remark.state, "in_progress")
        action = remark.cm_move("lifted")
        self.assertEqual(action["res_model"], "cm.remark.lift")
        config = self.env["cm.control.type"].cm_get_config()
        self.assertIn("T-EXT", [t["code"] for t in config["types"]])
        matrix = self.env["cm.building"].cm_get_matrix([("id", "=", self.building.id)])
        self.assertIn("due", matrix)
        dialog = element.action_new_control()
        self.assertEqual(dialog["target"], "new")
        self.assertEqual(dialog["context"]["default_element_id"], element.id)
