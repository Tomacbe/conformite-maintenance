from odoo import fields
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import CmCommon
from .test_paperless import PDF, _make_pdf


@tagged("post_install", "-at_install")
class TestFireFile(CmCommon):
    def test_lines_and_annexes(self):
        today = fields.Date.context_today(self.building)
        # Contrôle avec rapport PDF joint
        rgie = self.env["cm.control"].create(
            {"element_id": self.element(self.type_building).id, "date": today}
        )
        attachment = self.env["ir.attachment"].create(
            {"name": "rgie.pdf", "raw": PDF, "mimetype": "application/pdf",
             "res_model": "cm.control", "res_id": rgie.id}
        )
        rgie.message_post(body="Rapport", attachment_ids=attachment.ids)
        rgie.action_done()
        self.assertEqual(rgie.message_main_attachment_id, attachment)
        # Contrôle interne avec check-list, sans PDF
        evac = self.env["cm.control"].create({"element_id": self.element(self.type_checklist).id})
        evac.checklist_line_ids.filtered(lambda line: not line.display_type).answer = "ok"
        evac.action_done()

        lines, not_applicable = self.building._cm_fire_file_lines()
        by_type = {line["element"].control_type_id: line for line in lines}
        self.assertEqual(by_type[self.type_building]["source"], "attachment")
        self.assertEqual(by_type[self.type_checklist]["source"], "checklist")
        self.assertFalse(by_type[self.type_equipment]["source"], "Pas de contrôle : pas d'annexe")
        self.assertEqual(
            sorted(line["annex"] for line in lines if line["annex"]), ["A1", "A2"]
        )
        self.assertFalse(not_applicable)
        self.assertEqual(self.building._cm_annex_pdf(by_type[self.type_building]), PDF)
        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "conformite_maintenance.action_report_control_sheet", evac.ids
        )
        self.assertIn("Se ferme seule", html.decode())

    def test_render_report(self):
        # En mode test, Odoo rend le rapport en HTML : on vérifie le contenu.
        self.element(self.type_equipment).write({"not_applicable": True, "na_reason": "Pas d'extincteurs ici"})
        content, fmt = self.building._cm_build_fire_file()
        self.assertEqual(fmt, "html")
        html = content.decode()
        self.assertIn("DOSSIER DE PRÉVENTION INCENDIE", html)
        self.assertIn("Bâtiment test", html)
        self.assertIn("Sommaire", html)
        self.assertIn("Pas d&#39;extincteurs ici", html.replace("'", "&#39;"))

    @mute_logger("pypdf._reader")
    def test_page_count(self):
        self.assertEqual(self.building._cm_page_count(PDF), 1)
        self.assertEqual(self.building._cm_page_count(b"pas un pdf"), 0)


@tagged("post_install", "-at_install")
class TestFireFilePdf(HttpCase):
    """Rendu PDF réel (wkhtmltopdf doit joindre le serveur de test pour les styles)."""

    def test_real_pdf_with_page_numbers(self):
        report = self.env["ir.actions.report"]
        if report.get_wkhtmltopdf_state() != "ok":
            self.skipTest("wkhtmltopdf n'est pas disponible")
        self.env["ir.config_parameter"].sudo().set_param("report.url", self.base_url())
        control_type = self.env["cm.control.type"].create(
            {"name": "Test PDF", "code": "T-PDF", "target": "building", "periodicity": 1}
        )
        profile = self.env["cm.building.profile"].create(
            {"name": "Profil PDF", "control_type_ids": [(6, 0, control_type.ids)]}
        )
        building = self.env["cm.building"].create({"name": "Bâtiment PDF", "profile_id": profile.id})
        control = self.env["cm.control"].create({"element_id": building.element_ids.id})
        attachment = self.env["ir.attachment"].create(
            {"name": "rapport.pdf", "raw": _make_pdf(pages=3), "mimetype": "application/pdf",
             "res_model": "cm.control", "res_id": control.id}
        )
        control.message_post(body="Rapport", attachment_ids=attachment.ids)
        control.action_done()

        building = building.with_context(force_report_rendering=True)
        content, fmt = building._cm_build_fire_file()
        self.assertEqual(fmt, "pdf")
        front, _fmt = report.with_context(force_report_rendering=True)._render_qweb_pdf(
            "conformite_maintenance.action_report_fire_file", building.ids
        )
        self.assertEqual(building._cm_page_count(content), building._cm_page_count(front) + 3)
        action = building.action_download_fire_file()
        self.assertEqual(action["type"], "ir.actions.act_url")
