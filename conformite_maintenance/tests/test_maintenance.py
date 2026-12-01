# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import base64
import io
from datetime import date, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import new_test_user

from .common import CmCommon
from .test_paperless import REQUEST, FakePaperless


class TestMaintenance(CmCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env["res.partner"].create(
            {"name": "Alarme Services SRL", "is_company": True, "phone": "+32 2 000 00 00"}
        )
        cls.plan = cls.env.ref("conformite_maintenance.cm_budget_plan")
        Account = cls.env["account.analytic.account"]
        cls.article = Account.search([("plan_id", "=", cls.plan.id), ("code", "=", "137/125-06")], limit=1) or Account.create(
            {"name": "Maintenance des installations de sécurité", "code": "137/125-06", "plan_id": cls.plan.id}
        )
        cls.today = fields.Date.context_today(cls.env.user)

    def _repair(self, amount=100.0, day=None, **values):
        values = dict(
            {
                "name": "Remplacement batterie",
                "maintenance_type": "corrective",
                "equipment_id": self.equipment.id,
                "request_date": day or self.today,
                "cm_partner_id": self.provider.id,
                "cm_line_ids": [(0, 0, {"name": "Batterie 12 V", "quantity": 1, "price_unit": amount})],
                "analytic_distribution": {str(self.article.id): 100},
            },
            **values,
        )
        return self.env["maintenance.request"].create(values)

    # ------------------------------------------------------------------
    def test_repair_is_not_a_control(self):
        """Un dépannage est compté sur l'équipement, sans toucher à la conformité."""
        element = self.equipment.cm_element_ids[:1]
        state_before = element.state
        controls_before = self.env["cm.control"].search_count([])
        repair = self._repair(186.0)
        self.assertTrue(repair.cm_is_repair)
        self.assertEqual(repair.cm_building_id, self.building)
        self.assertEqual(repair.cm_amount, 186.0)
        self.assertEqual(repair.cm_expense_state, "committed")
        self.assertEqual(self.env["cm.control"].search_count([]), controls_before)
        self.assertEqual(element.state, state_before)
        self.equipment.invalidate_recordset()
        self.assertEqual(self.equipment.cm_repair_count, 1)
        self.assertEqual(self.equipment.cm_repair_count_12m, 1)
        self.assertEqual(self.equipment.cm_repair_cost_year, 186.0)
        repair.cm_invoice_ref = "F-2026-1187"
        self.assertEqual(repair.cm_expense_state, "invoiced")
        # Une demande préventive n'est pas un dépannage.
        preventive = self._repair(50.0, maintenance_type="preventive")
        self.assertFalse(preventive.cm_is_repair)

    def test_repair_counts_old_repairs(self):
        self._repair(140.0, day=self.today - timedelta(days=500))
        self._repair(245.0)
        self.equipment.invalidate_recordset()
        self.assertEqual(self.equipment.cm_repair_count, 2)
        self.assertEqual(self.equipment.cm_repair_count_12m, 1)
        self.assertEqual(self.equipment.cm_repair_cost_total, 385.0)

    def test_contract_dates_and_state(self):
        Contract = self.env["cm.contract"]
        contract = Contract.create({
            "name": "Entretien intrusion",
            "partner_id": self.provider.id,
            "equipment_ids": [(6, 0, self.equipment.ids)],
            "date_start": self.today - timedelta(days=400),
            "date_end": self.today + timedelta(days=60),
            "notice_months": 3,
        })
        self.assertEqual(contract.state, "notice", "Résiliation déjà dépassée ou proche.")
        self.assertIn(contract, Contract.search([("state", "=", "notice")]))
        self.assertEqual(self.equipment.cm_contract_id, contract)
        self.assertEqual(self.equipment.cm_contract_phone, "+32 2 000 00 00")
        # Reconduction tacite : la période en cours avance.
        tacit = Contract.create({
            "name": "Ascenseurs",
            "date_start": date(2022, 7, 1),
            "date_end": date(2023, 6, 30),
            "renewal": "tacit",
            "renewal_months": 12,
            "notice_months": 6,
        })
        self.assertGreaterEqual(tacit.current_end, self.today)
        self.assertEqual(tacit.current_end.month, 6)
        self.assertNotEqual(tacit.state, "expired")
        expired = Contract.create({"name": "Chaudières", "date_end": self.today - timedelta(days=1)})
        self.assertEqual(expired.state, "expired")
        # Un dépannage reprend le contrat de l'équipement.
        repair = self._repair(80.0)
        self.assertEqual(repair.cm_contract_id, contract)
        self.assertEqual(contract.repair_count, 1)

    def test_contract_amount_for_year(self):
        contract = self.env["cm.contract"].create({
            "name": "Télésurveillance",
            "amount_annual": 1200.0,
            "date_start": date(2026, 7, 1),
            "date_end": date(2028, 6, 30),
        })
        self.assertEqual(contract._cm_amount_for_year(2026), 600.0)
        self.assertEqual(contract._cm_amount_for_year(2027), 1200.0)
        self.assertEqual(contract._cm_amount_for_year(2028), 600.0)
        self.assertEqual(contract._cm_amount_for_year(2029), 0.0)

    def test_budget_consumption_and_projection(self):
        year = self.today.year
        self.env["cm.budget.line"].search([("account_id", "=", self.article.id), ("year", "=", year)]).unlink()
        self.env["cm.contract"].search([]).analytic_distribution = False
        self.env["maintenance.request"].search([]).analytic_distribution = False
        line = self.env["cm.budget.line"].create({
            "account_id": self.article.id,
            "year": year,
            "amount_initial": 1000.0,
            "amount_mb1": 200.0,
            "amount_mb2": -100.0,
        })
        self.assertEqual(line.amount_adjusted, 1100.0)
        self.env["cm.contract"].create({
            "name": "Entretien intrusion",
            "amount_annual": 600.0,
            "date_start": date(year, 1, 1),
            "date_end": date(year + 2, 12, 31),
            "analytic_distribution": {str(self.article.id): 100},
        })
        self._repair(300.0)
        self._repair(100.0, cm_invoice_ref="F-1", analytic_distribution={str(self.article.id): 50})
        line.invalidate_recordset()
        self.assertEqual(line.amount_contracts, 600.0)
        self.assertEqual(line.amount_committed, 300.0)
        self.assertEqual(line.amount_invoiced, 50.0)
        self.assertEqual(line.amount_consumed, 950.0)
        # Pas d'historique : la projection est le consommé.
        self.assertEqual(line.amount_projection, 950.0)
        self.assertEqual(line.state, "ok")
        # Historique de dépannages sur 3 exercices → moyenne mensuelle sur les mois restants.
        self._repair(3600.0, day=date(year - 1, 6, 1))
        line.invalidate_recordset()
        remaining = 12 - self.today.month
        self.assertAlmostEqual(line.amount_projection, 950.0 + 100.0 * remaining)
        if remaining > 2:
            self.assertEqual(line.state, "ko")

    def test_budget_import(self):
        import openpyxl

        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Article", "Libellé", "Budget initial", "MB1", "MB2"])
        sheet.append(["137/125-06", "Installations de sécurité", 20000, 0, "1 500,00"])
        sheet.append(["137/125-48", "Ascenseurs", 18000, 2000, None])
        buffer = io.BytesIO()
        workbook.save(buffer)
        wizard = self.env["cm.budget.import"].create({
            "year": 2031,
            "file": base64.b64encode(buffer.getvalue()),
            "filename": "budget.xlsx",
        })
        wizard.action_import()
        lines = self.env["cm.budget.line"].search([("year", "=", 2031)])
        self.assertEqual(len(lines), 2)
        security = lines.filtered(lambda l: l.code == "137/125-06")
        self.assertEqual(security.account_id, self.article, "Article existant réutilisé.")
        self.assertEqual(security.amount_mb2, 1500.0)
        self.assertEqual(security.amount_adjusted, 21500.0)
        lifts = lines.filtered(lambda l: l.code == "137/125-48")
        self.assertEqual(lifts.account_id.plan_id, self.plan)
        self.assertEqual(lifts.amount_adjusted, 20000.0)
        # Réimport après MB : mise à jour, pas de doublon.
        wizard2 = self.env["cm.budget.import"].create({
            "year": 2031, "file": base64.b64encode(buffer.getvalue()), "filename": "budget.xlsx",
        })
        wizard2.action_import()
        self.assertEqual(self.env["cm.budget.line"].search_count([("year", "=", 2031)]), 2)
        self.assertEqual(wizard.action_template()["type"], "ir.actions.act_url")

    def test_phone_lines(self):
        category = self.env["maintenance.equipment.category"].create(
            {"name": "Test intrusion", "cm_requires_line": True}
        )
        alarm = self.env["maintenance.equipment"].create(
            {"name": "Centrale intrusion", "building_id": self.building.id, "category_id": category.id}
        )
        fire = self.env["maintenance.equipment"].create(
            {"name": "Centrale incendie", "building_id": self.building.id, "category_id": category.id}
        )
        Equipment = self.env["maintenance.equipment"]
        self.assertIn(alarm, Equipment.search([("cm_missing_line", "=", True)]))
        line = self.env["cm.phone.line"].create({
            "name": "0470 00 00 01", "line_type": "gsm", "sim_number": "8932004471",
            "building_id": self.building.id,
        })
        (alarm + fire).cm_phone_line_id = line
        self.assertNotIn(alarm, Equipment.search([("cm_missing_line", "=", True)]))
        self.assertEqual(line.equipment_count, 2)
        self.assertEqual(alarm.cm_phone_line_shared_ids, fire)
        # Recherche par numéro sans espaces ou par SIM.
        self.assertIn(line, self.env["cm.phone.line"].search([("name", "ilike", "0470")]))
        self.assertEqual(self.env["cm.phone.line"].name_search("8932004471")[0][0], line.id)

    def test_memo_visible_only_for_infra(self):
        self.equipment.cm_memo = "<p>Code installateur 1234</p>"
        agent = new_test_user(self.env, login="agent_cm", groups="conformite_maintenance.group_cm_agent")
        with self.assertRaises(AccessError):
            self.equipment.with_user(agent).read(["cm_memo"])
        agent.group_ids += self.env.ref("conformite_maintenance.group_cm_infra")
        self.assertIn("1234", self.equipment.with_user(agent).read(["cm_memo"])[0]["cm_memo"])
        # L'agent voit et encode les dépannages.
        repair = self._repair(10.0)
        self.assertEqual(self.env["maintenance.request"].with_user(agent).search([("id", "=", repair.id)]), repair)


class TestPaperlessRepair(CmCommon):
    """Document « Dépannage » dans Paperless : prestataire, bâtiment, équipement ; jamais un contrôle."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        for key, value in {"enabled": "True", "url": "https://paperless.test", "token": "t"}.items():
            params.set_param("conformite_maintenance.paperless_" + key, value)
        cls.alarm = cls.env["res.partner"].create({"name": "Extinctor SRL", "is_company": True})

    def _fake(self):
        fake = FakePaperless()
        fake.named["tags"] = {5: "Contrat", 6: "Documentation", 7: "Dépannage"}
        fake.fields.append({"id": 4, "name": "Équipement", "data_type": "string", "extra_data": {}})
        return fake

    def _add(self, fake, doc_id, equipment="Extincteurs RDC", date="2026-11-18"):
        fake.add(doc_id, "BT", "abc", date=date)
        doc = fake.documents[doc_id]
        doc["tags"] = [7]
        doc["title"] = f"Bon d'intervention {doc_id}"
        if equipment:
            doc["custom_fields"].append({"field": 4, "value": equipment})

    def test_repair_from_paperless(self):
        fake = self._fake()
        self._add(fake, 80)
        self._add(fake, 81)  # facture du même jour : même dépannage
        self._add(fake, 82, equipment=None)
        controls_before = self.env["cm.control"].search_count([])
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        self.assertEqual(self.env["cm.control"].search_count([]), controls_before,
                         "Un dépannage n'est jamais un contrôle.")
        Document = self.env["cm.paperless.document"]
        first = Document.search([("paperless_id", "=", 80)])
        self.assertEqual(first.kind, "repair")
        self.assertEqual(first.state, "linked")
        repair = first.repair_id
        self.assertTrue(repair.cm_is_repair)
        self.assertEqual(repair.equipment_id, self.equipment)
        self.assertEqual(repair.cm_partner_id, self.alarm)
        self.assertEqual(str(repair.request_date), "2026-11-18")
        self.assertEqual(repair.cm_source, "paperless")
        self.assertTrue(repair.message_main_attachment_id)
        second = Document.search([("paperless_id", "=", 81)])
        self.assertEqual(second.repair_id, repair, "Même équipement, même jour : un seul dépannage.")
        # Sans équipement : à rattacher, puis dépannage à la main.
        third = Document.search([("paperless_id", "=", 82)])
        self.assertEqual(third.state, "to_link")
        self.assertEqual(third.building_id, self.building)
        third.equipment_id = self.equipment
        third.date_value = "2026-11-20"
        with patch(REQUEST, side_effect=fake):
            action = third.action_link()
        self.assertEqual(action["res_model"], "maintenance.request")
        self.assertNotEqual(third.repair_id, repair)
        # Une nouvelle synchronisation ne recrée rien.
        count = self.env["maintenance.request"].search_count([])
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        self.assertEqual(self.env["maintenance.request"].search_count([]), count)
        # Non avenu : le dépannage créé depuis Paperless sans pièces est retiré.
        new_repair = third.repair_id
        third.action_ignore()
        self.assertFalse(new_repair.exists())
        self.assertEqual(third.state, "ignored")
