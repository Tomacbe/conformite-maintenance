from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.conformite_maintenance.models.cm_college_report import last_quarter, quarter_start

from .common import CmCommon


@tagged("post_install", "-at_install")
class TestCollegeReport(CmCommon):
    def setUp(self):
        super().setUp()
        self.today = fields.Date.context_today(self.building)

    def _done(self, element, day, result="ok"):
        control = self.env["cm.control"].create({"element_id": element.id, "date": day})
        control.action_done()
        if result != "ok":
            control.result = result
        return control

    def test_quarters(self):
        start, end = last_quarter(fields.Date.to_date("2026-11-28"))
        self.assertEqual(str(start), "2026-07-01")
        self.assertEqual(str(end), "2026-09-30")
        start, end = last_quarter(fields.Date.to_date("2026-02-10"))
        self.assertEqual((str(start), str(end)), ("2025-10-01", "2025-12-31"))
        self.assertEqual(str(quarter_start(fields.Date.to_date("2026-12-31"))), "2026-10-01")

    def test_state_at_past_date(self):
        element = self.element(self.type_equipment)  # 12 mois, alerte 60 jours
        self._done(element, self.today - relativedelta(months=14))
        self._done(element, self.today - relativedelta(months=1))
        self.assertEqual(element.state, "valid")
        just_before = self.today - relativedelta(months=1) - timedelta(days=1)
        self.assertEqual(element._cm_state_at(just_before)[0], "expired")
        self.assertEqual(element._cm_state_at(self.today - relativedelta(months=13))[0], "valid")
        self.assertEqual(element._cm_state_at(self.today - relativedelta(months=15))[0], "missing")
        self.assertEqual(element._cm_state_at(self.today), (element.state, element.valid_until))

    def test_report_compares_quarter(self):
        equipment_element = self.element(self.type_equipment)
        building_element = self.element(self.type_building)
        self.element(self.type_checklist).write({"not_applicable": True, "na_reason": "Test"})
        # Avant la période : extincteurs expirés, RGIE manquant.
        self._done(equipment_element, self.today - relativedelta(months=16))
        # Pendant la période : les deux sont régularisés.
        self._done(equipment_element, self.today - timedelta(days=20))
        self._done(building_element, self.today - timedelta(days=10))
        remark = self.env["cm.remark"].create({
            "name": "Porte coupe-feu bloquée",
            "element_id": building_element.id,
            "deadline": self.today - timedelta(days=1),
            "priority": "1",
        })

        report = self.env["cm.college.report"].create({
            "period": "custom",
            "date_from": self.today - timedelta(days=60),
            "date_to": self.today,
        })
        report._cm_prepare()
        start, end = report.snapshot_start_id, report.snapshot_end_id
        self.assertEqual(start.method, "rebuilt")
        self.assertEqual(end.method, "live")
        line_start = start.line_ids.filtered(lambda l: l.building_id == self.building)
        line_end = end.line_ids.filtered(lambda l: l.building_id == self.building)
        self.assertEqual(line_start.applicable_count, 2)
        self.assertEqual((line_start.expired_count, line_start.missing_count), (1, 1))
        self.assertEqual(line_start.rate, 0)
        self.assertEqual(line_end.rate, 100)
        self.assertEqual(line_end.na_count, 1)
        self.assertEqual(line_end.late_remark_count, 1)
        self.assertEqual(line_start.open_remark_count, 0, "La remarque n'existait pas encore.")

        data = report._cm_report_data()
        self.assertEqual(data["delta"]["rate"], end.rate - start.rate)
        self.assertEqual(len(data["controls_done"].filtered(lambda c: c.building_id == self.building)), 2)
        self.assertIn(remark, data["late_remarks"])
        self.assertFalse([a for a in data["attention"] if a["element"].building_id == self.building])

        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "conformite_maintenance.action_report_college", report.ids
        )
        html = html.decode()
        self.assertIn("Rapport au collège communal", html)
        self.assertIn("Bâtiment test", html)
        self.assertIn("Porte coupe-feu bloquée", html)
        self.assertNotIn("Annexe", html, "Pas de pièces justificatives dans ce rapport.")

    def test_quarter_close_cron_and_reuse(self):
        Snapshot = self.env["cm.compliance.snapshot"]
        Snapshot._cron_quarter_close()
        yesterday = self.today - timedelta(days=1)
        closing = Snapshot.search([("date", "=", yesterday), ("origin", "=", "quarter")])
        self.assertEqual(len(closing), 1)
        self.assertEqual(closing.method, "live")
        Snapshot._cron_quarter_close()
        self.assertEqual(Snapshot.search_count([("date", "=", yesterday), ("origin", "=", "quarter")]), 1)
        # Un rapport qui démarre aujourd'hui reprend la clôture d'hier comme point de départ.
        report = self.env["cm.college.report"].create(
            {"period": "custom", "date_from": self.today, "date_to": self.today}
        )
        report._cm_prepare()
        self.assertEqual(report.snapshot_start_id, closing)


@tagged("post_install", "-at_install")
class TestCollegeReportPdf(HttpCase):
    """Rendu PDF réel (wkhtmltopdf doit joindre le serveur de test pour les styles)."""

    def test_generate_keeps_pdf_and_history(self):
        if self.env["ir.actions.report"].get_wkhtmltopdf_state() != "ok":
            self.skipTest("wkhtmltopdf n'est pas disponible")
        self.env["ir.config_parameter"].sudo().set_param("report.url", self.base_url())
        today = fields.Date.context_today(self.env.user)
        self.env["cm.building"].create({"name": "Bâtiment PDF"}).action_generate_elements()
        report = self.env["cm.college.report"].create({"period": "current"})
        self.assertEqual(report.date_from, quarter_start(today))
        self.assertEqual(report.date_to, today)
        report = report.with_context(force_report_rendering=True)
        action = report.action_generate()
        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertEqual(report.state, "done")
        self.assertEqual(report.attachment_id.mimetype, "application/pdf")
        self.assertTrue(report.attachment_id.raw.startswith(b"%PDF"))
        self.assertTrue(report.snapshot_end_id.line_ids)
        self.assertTrue(report.message_ids.attachment_ids)
