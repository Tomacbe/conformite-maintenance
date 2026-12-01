# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import base64
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

PDF = base64.b64encode(b"%PDF-1.4\n%%EOF\n")


class TestContactsAndHome(TransactionCase):
    def test_partner_role_and_control_body(self):
        role = self.env.ref("conformite_maintenance.partner_role_control_body")
        body = self.env["res.partner"].create(
            {"name": "Organisme test", "cm_role_ids": [(4, role.id)], "cm_description": "RGIE"}
        )
        other = self.env["res.partner"].create({"name": "Contact sans type"})
        self.assertTrue(body.cm_is_control_body)
        self.assertFalse(other.cm_is_control_body)
        found = self.env["res.partner"].search([("cm_is_control_body", "=", True)])
        self.assertIn(body, found)
        self.assertNotIn(other, found)
        self.assertIn(other, self.env["res.partner"].search([("cm_is_control_body", "=", False)]))
        self.assertIn(body, role.partner_ids)

    def test_home_action_for_app_users(self):
        action = self.env.ref("conformite_maintenance.cm_matrix_action")
        agent = new_test_user(self.env, "cm_home_agent", groups="conformite_maintenance.group_cm_agent")
        self.assertEqual(agent.action_id.id, action.id)
        outsider = new_test_user(self.env, "cm_home_outsider", groups="base.group_user")
        self.assertFalse(outsider.action_id)
        outsider.write({"group_ids": [(4, self.env.ref("conformite_maintenance.group_cm_user").id)]})
        self.assertEqual(outsider.action_id.id, action.id)

    def test_home_action_respects_choice_and_setting(self):
        discuss = self.env["ir.actions.client"].create({"name": "Autre accueil", "tag": "cm_test_other"})
        user = new_test_user(self.env, "cm_home_choice", groups="base.group_user")
        user.action_id = discuss.id
        user.write({"group_ids": [(4, self.env.ref("conformite_maintenance.group_cm_user").id)]})
        self.assertEqual(user.action_id.id, discuss.id, "un choix personnel n'est pas écrasé")
        user._cm_apply_home_action(force=True)
        self.assertEqual(user.action_id.id, self.env.ref("conformite_maintenance.cm_matrix_action").id)
        self.env["ir.config_parameter"].set_param("conformite_maintenance.home_on_login", "False")
        later = new_test_user(self.env, "cm_home_off", groups="conformite_maintenance.group_cm_user")
        self.assertFalse(later.action_id)


@tagged("post_install", "-at_install")
class TestPaperlessPreview(HttpCase):
    def setUp(self):
        super().setUp()
        param = self.env["ir.config_parameter"]
        param.set_param("conformite_maintenance.paperless_enabled", "True")
        param.set_param("conformite_maintenance.paperless_url", "http://paperless.test")
        param.set_param("conformite_maintenance.paperless_token", "x")
        building = self.env["cm.building"].create({"name": "Bâtiment aperçu"})
        self.control = self.env["cm.control"].create(
            {"element_id": building.element_ids[0].id, "paperless_document_id": 4242}
        )
        new_test_user(self.env, "cm_viewer", groups="conformite_maintenance.group_cm_user")

    def _fake(self, method, path, **kwargs):
        class Response:
            content = b"%PDF-1.4 fake"
            headers = {"Content-Type": "application/pdf"}

        self.requested = path
        return Response()

    def test_preview_known_document_only(self):
        self.authenticate("cm_viewer", "cm_viewer")
        with patch.object(type(self.env["cm.paperless"]), "_cm_request", self._fake):
            response = self.url_open("/conformite/paperless/4242/preview")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, b"%PDF-1.4 fake")
            self.assertEqual(self.requested, "/api/documents/4242/preview/")
            unknown = self.url_open("/conformite/paperless/999/preview")
            self.assertEqual(unknown.status_code, 404)

    def test_control_attachment_listed(self):
        attachment = self.env["ir.attachment"].create(
            {"name": "rapport.pdf", "datas": PDF, "res_model": "cm.control", "res_id": self.control.id}
        )
        self.control._message_set_main_attachment_id(attachment, force=True)
        self.control.write({"state": "done", "result": "ok"})
        row = self.control.element_id._cm_row()
        self.assertEqual(row["proof"]["id"], attachment.id)
        self.assertEqual(row["proof"]["mimetype"], "application/pdf")


class TestVocabulary(TransactionCase):
    """Équipement (chaudière) → contrôle (entretien de cette chaudière) → interventions."""

    def setUp(self):
        super().setUp()
        category = self.env["maintenance.equipment.category"].create({"name": "Test chaudières"})
        self.control_type = self.env["cm.control.type"].create(
            {
                "name": "Entretien chaudière",
                "code": "T-CH",
                "target": "equipment",
                "equipment_category_ids": [(4, category.id)],
                "periodicity": 1,
                "periodicity_unit": "year",
            }
        )
        self.building = self.env["cm.building"].create({"name": "École du centre test"})
        self.boiler = self.env["maintenance.equipment"].create(
            {"name": "Chaudière Remeha", "category_id": category.id, "building_id": self.building.id}
        )
        self.element = self.boiler.cm_element_ids

    def test_control_named_after_type_and_equipment(self):
        self.assertEqual(len(self.element), 1)
        self.assertEqual(self.element.name, "Entretien chaudière · Chaudière Remeha")
        self.element.name = "Entretien chaudière gaz (grande salle)"
        self.assertEqual(self.element.display_name, "Entretien chaudière gaz (grande salle) · Chaudière Remeha")

    def test_valid_until_can_be_corrected(self):
        intervention = self.env["cm.control"].create(
            {"element_id": self.element.id, "date": "2026-03-01", "state": "done", "result": "ok"}
        )
        self.assertEqual(str(intervention.valid_until), "2027-03-01")
        intervention.valid_until = "2026-12-31"
        self.assertEqual(str(self.element.valid_until), "2026-12-31")

    def test_paperless_dates_used_for_intervention(self):
        document = self.env["cm.paperless.document"].create(
            {
                "paperless_id": 777,
                "state": "to_link",
                "date_value": "2026-05-10",
                "building_id": self.building.id,
                "element_id": self.element.id,
            }
        )
        self.assertEqual(str(document.next_date), "2027-05-10")
        document.next_date = "2027-01-15"
        with patch.object(type(self.env["cm.paperless"]), "_cm_download", lambda *a: False), patch.object(
            type(self.env["cm.paperless"]), "_cm_safe_write_back", lambda *a: False
        ):
            intervention = document._cm_create_control()
        self.assertEqual(str(intervention.date), "2026-05-10")
        self.assertEqual(str(intervention.valid_until), "2027-01-15")

    def _doc(self, paperless_id, **values):
        values.setdefault("state", "to_link")
        return self.env["cm.paperless.document"].create(dict(values, paperless_id=paperless_id))

    def _match(self, documents):
        service = type(self.env["cm.paperless"])
        with patch.object(service, "_cm_download", lambda *a: b"%PDF-1.4"), patch.object(
            service, "_cm_safe_write_back", lambda *a: False
        ):
            documents._cm_try_match()

    def test_paperless_statuses(self):
        nothing = self._doc(801, building_value="Inconnu")
        building_only = self._doc(802, building_value="École du centre test")
        by_equipment = self._doc(
            803, building_value="École du centre test", equipment_value="Chaudière Remeha",
            date_value="2026-02-01",
        )
        self._match(nothing | building_only | by_equipment)
        self.assertEqual(nothing.state, "ignored")
        self.assertEqual(building_only.state, "to_link")
        self.assertEqual(building_only.building_id, self.building)
        self.assertEqual(by_equipment.state, "linked")
        self.assertEqual(by_equipment.equipment_id, self.boiler)
        self.assertEqual(by_equipment.control_id.element_id, self.element)

    def test_paperless_grouped_by_date(self):
        planned = self.env["cm.control"].create(
            {"element_id": self.element.id, "date": "2026-09-01", "state": "planned"}
        )
        common = {"building_value": "École du centre test", "equipment_value": "Chaudière Remeha"}
        report = self._doc(811, date_value="2026-09-03", **common)
        certificate = self._doc(812, date_value="2026-09-03", **common)
        older = self._doc(813, date_value="2025-09-02", **common)
        self._match(report)
        self._match(certificate | older)
        self.assertEqual(report.control_id, planned, "L'intervention prévue reçoit le rapport.")
        self.assertEqual(certificate.control_id, planned, "Même date : même intervention.")
        self.assertNotEqual(older.control_id, planned, "Autre date : autre intervention.")
        self.assertEqual(planned.state, "proposed")
        self.assertEqual(len(planned.paperless_doc_ids), 2)
        self.assertEqual(len(self.element.control_ids), 2)

    def test_ignore_linked_document_and_pick_from_intervention(self):
        common = {"building_value": "École du centre test", "equipment_value": "Chaudière Remeha"}
        report = self._doc(821, date_value="2026-04-01", document_type_name="Rapport de contrôle", **common)
        self._match(report)
        intervention = report.control_id
        self.assertEqual(intervention.state, "proposed")
        self.assertEqual(report.document_type_id.name, "Rapport de contrôle")
        self.assertEqual(report.element_state, "missing")
        report.action_ignore()
        self.assertEqual(report.state, "ignored")
        self.assertFalse(report.control_id)
        self.assertEqual(intervention.state, "cancel", "Intervention vide proposée : annulée.")
        # Plus tard, on choisit le document depuis une intervention saisie à la main
        manual = self.env["cm.control"].create({"element_id": self.element.id, "date": "2026-04-02"})
        with patch.object(type(self.env["cm.paperless"]), "_cm_download", lambda *a: b"%PDF-1.4"), patch.object(
            type(self.env["cm.paperless"]), "_cm_safe_write_back", lambda *a: False
        ):
            manual.paperless_pick_id = report
        self.assertEqual(report.state, "linked")
        self.assertEqual(report.control_id, manual)
        self.assertEqual(manual.paperless_document_id, 821)

    def test_remarks_follow_inspector_and_report(self):
        inspector = self.env["res.partner"].create({"name": "Chauffagiste test", "is_company": True})
        intervention = self.env["cm.control"].create(
            {"element_id": self.element.id, "date": "2026-05-01", "provider_id": inspector.id,
             "remark_ids": [(0, 0, {"name": "Fuite au circulateur", "element_id": self.element.id})]}
        )
        remark = intervention.remark_ids
        self.assertEqual(remark.inspector_id, inspector)
        self.assertEqual(remark.equipment_id, self.boiler)
        for xmlid in ("action_report_remarks_by_inspector", "action_report_remarks_by_equipment"):
            html, _type = self.env["ir.actions.report"]._render_qweb_html(
                f"conformite_maintenance.{xmlid}", remark.ids
            )
            self.assertIn(b"Fuite au circulateur", html)
        self.assertIn(b"Chauffagiste test", self.env["ir.actions.report"]._render_qweb_html(
            "conformite_maintenance.action_report_remarks_by_inspector", remark.ids)[0])

    def test_paperless_remarks_become_remarks_to_lift(self):
        inspector = self.env["res.partner"].create({"name": "Organisme test", "is_company": True})
        document = self._doc(
            831, building_value="École du centre test", equipment_value="Chaudière Remeha",
            date_value="2026-06-01", correspondent_name="Organisme test", result="remarks",
            remark_line_ids=[(0, 0, {"name": "Brûleur encrassé", "priority": "1"}),
                             (0, 0, {"name": "Étiquette manquante"})],
        )
        self._match(document)
        intervention = document.control_id
        self.assertEqual(intervention.result, "remarks")
        self.assertEqual(intervention.provider_id, inspector)
        self.assertEqual(len(intervention.remark_ids), 2)
        self.assertEqual(set(intervention.remark_ids.mapped("inspector_id")), {inspector})
        self.assertTrue(all(document.remark_line_ids.mapped("remark_id")))
        # Lever en disant qui l'a fait : écrit dans les deux discussions
        remark = intervention.remark_ids.filtered(lambda r: r.priority == "1")
        wizard = self.env["cm.remark.lift"].with_context(default_remark_ids=remark.ids).create(
            {"lifted_by": "provider", "partner_id": inspector.id, "note": "Brûleur nettoyé."}
        )
        wizard.action_confirm()
        self.assertEqual(remark.state, "lifted")
        self.assertEqual(remark.lifted_by, "Organisme test")
        self.assertIn("Organisme test", remark.message_ids[0].body)
        self.assertIn("Brûleur nettoyé", intervention.message_ids[0].body)

    def test_matrix_prefs_and_profile_button(self):
        self.env["cm.building"].cm_save_matrix_prefs({"hidden_types": [self.control_type.id], "bogus": 1})
        prefs = self.env["cm.building"].cm_get_matrix()["prefs"]
        self.assertEqual(prefs, {"hidden_types": [self.control_type.id]})
        profile = self.env["cm.building.profile"].create(
            {"name": "Profil test", "control_type_ids": [(4, self.control_type.id)]}
        )
        self.building.profile_id = profile
        action = profile.action_generate_elements()
        self.assertEqual(action["tag"], "display_notification")

    def test_equipment_contract_and_documents(self):
        """Anciens « contrats » d'équipement → contrats de maintenance (reprise 19.0.0.1.0)."""
        today = fields.Date.context_today(self.boiler)
        Document = self.env["cm.equipment.document"]
        old = Document.create({"equipment_id": self.boiler.id, "name": "Ancien contrat",
                               "doc_type": "contract", "date_end": today - timedelta(days=10)})
        current = Document.create({"equipment_id": self.boiler.id, "name": "Contrat 2026-2029",
                                   "doc_type": "contract",
                                   "date_start": today - timedelta(days=30),
                                   "date_end": today + timedelta(days=900), "file": PDF,
                                   "file_name": "contrat.pdf"})
        manual = Document.create({"equipment_id": self.boiler.id, "doc_type": "manual", "name": "Mode d'emploi"})
        self.assertFalse(old.is_active)
        self.assertEqual(current.file_mimetype, "application/pdf")
        self.assertIn("/file/", current.action_open_file()["url"])
        contracts = self.env["cm.contract"]._cm_migrate_legacy_contracts()
        self.assertEqual(len(contracts), 2)
        self.assertFalse(current.exists(), "L'ancienne fiche est remplacée par le contrat.")
        self.assertEqual(self.boiler.cm_document_count, 1)
        self.assertEqual(self.boiler.cm_document_ids, manual)
        new_current = self.boiler.cm_contract_id
        self.assertEqual(new_current.name, "Contrat 2026-2029")
        self.assertEqual(new_current.equipment_ids, self.boiler)
        self.assertEqual(new_current.message_main_attachment_id.mimetype, "application/pdf")
        self.assertEqual(len(self.boiler.cm_contract_ids), 2)
