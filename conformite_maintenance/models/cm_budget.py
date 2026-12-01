# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from collections import defaultdict
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

BUDGET_STATES = [("ok", "Dans le budget"), ("soon", "Dépassement léger"), ("ko", "Dépassement")]


def distribution_shares(distribution):
    """{"12": 100} ou {"12,15": 50} → [(12, 0.5), (15, 0.5)] (part de chaque compte)."""
    for key, percentage in (distribution or {}).items():
        for account_id in str(key).split(","):
            if account_id.strip().isdigit():
                yield int(account_id), (percentage or 0.0) / 100.0


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    cm_budget_line_ids = fields.One2many(
        "cm.budget.line", "account_id", string="Budgets (conformité et maintenance)"
    )


class CmBudgetLine(models.Model):
    """Budget d'un article budgétaire (compte analytique) pour un exercice.

    Budget initial + MB1 + MB2 ; consommé par les contrats de maintenance et les dépannages
    qui portent cet article dans leur distribution analytique.
    """

    _name = "cm.budget.line"
    _description = "Budget par article budgétaire"
    _order = "year desc, code, id"
    _rec_name = "display_name"

    account_id = fields.Many2one(
        "account.analytic.account",
        string="Article budgétaire",
        required=True,
        index=True,
        ondelete="restrict",
        domain=lambda self: [("plan_id", "=", self.env.ref(
            "conformite_maintenance.cm_budget_plan", raise_if_not_found=False).id or 0)],
    )
    code = fields.Char(related="account_id.code", store=True, string="Article")
    label = fields.Char(related="account_id.name", string="Libellé")
    year = fields.Integer(
        string="Exercice", required=True, index=True,
        default=lambda self: fields.Date.context_today(self).year,
    )
    company_id = fields.Many2one(
        "res.company", string="Société", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    amount_initial = fields.Monetary(string="Budget initial")
    amount_mb1 = fields.Monetary(string="MB1")
    amount_mb2 = fields.Monetary(string="MB2")
    amount_adjusted = fields.Monetary(
        string="Budget ajusté", compute="_compute_adjusted", store=True,
        help="Budget initial + modifications budgétaires (MB1, MB2).",
    )
    amount_contracts = fields.Monetary(string="Contrats", compute="_compute_consumption")
    amount_committed = fields.Monetary(string="Dépannages engagés", compute="_compute_consumption")
    amount_invoiced = fields.Monetary(string="Dépannages facturés", compute="_compute_consumption")
    amount_repairs = fields.Monetary(string="Dépannages", compute="_compute_consumption")
    amount_consumed = fields.Monetary(string="Consommé", compute="_compute_consumption")
    consumed_rate = fields.Float(string="Consommation (%)", compute="_compute_consumption")
    amount_projection = fields.Monetary(
        string="Projection au 31/12", compute="_compute_consumption",
        help="Contrats de l'exercice + dépannages engagés et facturés + moyenne mensuelle des "
        "dépannages des 3 exercices précédents pour les mois restants.",
    )
    amount_available = fields.Monetary(string="Disponible projeté", compute="_compute_consumption")
    state = fields.Selection(BUDGET_STATES, string="Situation", compute="_compute_consumption")
    note = fields.Text(string="Notes")

    _account_year_unique = models.Constraint(
        "UNIQUE(account_id, year, company_id)",
        "Cet article budgétaire a déjà un budget pour cet exercice.",
    )

    @api.depends("code", "label", "year")
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.year} · {line.code or ''} {line.label or ''}".strip()

    @api.depends("amount_initial", "amount_mb1", "amount_mb2")
    def _compute_adjusted(self):
        for line in self:
            line.amount_adjusted = line.amount_initial + line.amount_mb1 + line.amount_mb2

    @api.constrains("year")
    def _check_year(self):
        for line in self:
            if not 2000 <= line.year <= 2100:
                raise ValidationError(_("Exercice invalide : %s", line.year))

    # ------------------------------------------------------------------
    @api.model
    def _cm_repair_amounts(self, years, account_ids):
        """{(compte, année): {"committed": x, "invoiced": y, "by_month": {mois: z}}}."""
        result = defaultdict(lambda: {"committed": 0.0, "invoiced": 0.0})
        requests = self.env["maintenance.request"].search([
            ("cm_is_repair", "=", True),
            ("cm_year", "in", list(years)),
            ("cm_expense_state", "in", ("committed", "invoiced")),
            ("distribution_analytic_account_ids", "in", list(account_ids)),
        ])
        for request in requests:
            for account_id, share in distribution_shares(request.analytic_distribution):
                if account_id in account_ids:
                    bucket = result[(account_id, request.cm_year)]
                    bucket[request.cm_expense_state] += request.cm_amount * share
        return result

    @api.model
    def _cm_contract_amounts(self, years, account_ids):
        result = defaultdict(float)
        contracts = self.env["cm.contract"].search(
            [("distribution_analytic_account_ids", "in", list(account_ids))]
        )
        for contract in contracts:
            for year in years:
                amount = contract._cm_amount_for_year(year)
                if not amount:
                    continue
                for account_id, share in distribution_shares(contract.analytic_distribution):
                    if account_id in account_ids:
                        result[(account_id, year)] += amount * share
        return result

    def _compute_consumption(self):
        today = fields.Date.context_today(self)
        account_ids = set(self.account_id.ids)
        years = set()
        for year in set(self.mapped("year")):
            years |= {year, year - 1, year - 2, year - 3}
        repairs = self._cm_repair_amounts(years, account_ids) if account_ids else {}
        contracts = self._cm_contract_amounts(set(self.mapped("year")), account_ids) if account_ids else {}
        for line in self:
            key = (line.account_id.id, line.year)
            bucket = repairs.get(key, {"committed": 0.0, "invoiced": 0.0})
            line.amount_contracts = contracts.get(key, 0.0)
            line.amount_committed = bucket["committed"]
            line.amount_invoiced = bucket["invoiced"]
            line.amount_repairs = line.amount_committed + line.amount_invoiced
            line.amount_consumed = line.amount_contracts + line.amount_repairs
            # Mois restants de l'exercice : moyenne mensuelle des 3 exercices précédents.
            if line.year == today.year:
                remaining = 12 - today.month
            elif line.year > today.year:
                remaining = 12
            else:
                remaining = 0
            history = [
                sum(repairs.get((line.account_id.id, line.year - offset), {}).values())
                for offset in (1, 2, 3)
            ]
            monthly = sum(history) / 36.0 if any(history) else 0.0
            line.amount_projection = line.amount_consumed + monthly * remaining
            line.amount_available = line.amount_adjusted - line.amount_projection
            line.consumed_rate = (
                100.0 * line.amount_consumed / line.amount_adjusted if line.amount_adjusted else 0.0
            )
            if line.amount_available >= 0:
                line.state = "ok"
            elif line.amount_adjusted and -line.amount_available <= 0.05 * line.amount_adjusted:
                line.state = "soon"
            else:
                line.state = "ko"

    # ------------------------------------------------------------------
    def _cm_analytic_domain(self):
        self.ensure_one()
        return [("distribution_analytic_account_ids", "in", self.account_id.ids)]

    def action_open_repairs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("conformite_maintenance.cm_repair_action")
        action["domain"] = self._cm_analytic_domain() + [("cm_year", "=", self.year)]
        action["context"] = {"default_analytic_distribution": {str(self.account_id.id): 100}}
        action["name"] = _("Dépannages · %s", self.display_name)
        return action

    def action_open_contracts(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("conformite_maintenance.cm_contract_action")
        action["domain"] = self._cm_analytic_domain()
        action["context"] = {"default_analytic_distribution": {str(self.account_id.id): 100}}
        action["name"] = _("Contrats · %s", self.display_name)
        return action

    @api.model
    def action_cm_import(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Importer le budget"),
            "res_model": "cm.budget.import",
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def _cm_plan(self):
        return self.env.ref("conformite_maintenance.cm_budget_plan")

    @api.model
    def _cm_year_bounds(self, year):
        return date(year, 1, 1), date(year, 12, 31)
