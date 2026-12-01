# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Importer le budget (articles budgétaires : initial, MB1, MB2) depuis un fichier Excel ou CSV."""
import base64
import io

from odoo import _, fields, models
from odoo.exceptions import UserError

from .cm_patrimoine_import import simplify

COLUMNS = {
    "code": ["article", "article budgetaire", "code", "n article", "numero d article"],
    "label": ["libelle", "intitule", "description", "nom"],
    "initial": ["budget initial", "initial", "bi", "montant initial"],
    "mb1": ["mb1", "mb 1", "modification budgetaire 1"],
    "mb2": ["mb2", "mb 2", "modification budgetaire 2"],
    "year": ["exercice", "annee"],
}
TEMPLATE_HEADERS = ["Article", "Libellé", "Budget initial", "MB1", "MB2"]


def to_amount(value):
    if value in (None, ""):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("€", "").replace(" ", "").replace(" ", "").strip()
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    try:
        return float(text or 0)
    except ValueError as error:
        raise UserError(_("Montant illisible : %s", value)) from error


class CmBudgetImport(models.TransientModel):
    _name = "cm.budget.import"
    _description = "Importer le budget"
    _inherit = ["cm.patrimoine.import"]

    year = fields.Integer(
        string="Exercice", required=True,
        default=lambda self: fields.Date.context_today(self).year,
        help="Utilisé quand le fichier n'a pas de colonne « Exercice ».",
    )
    template_filename = fields.Char(default="modele_budget.xlsx")

    def _map_headers(self, header):
        mapping = {}
        for index, title in enumerate(header):
            key = simplify(title)
            for column, names in COLUMNS.items():
                if key in names and column not in mapping:
                    mapping[column] = index
                    break
        if "code" not in mapping:
            raise UserError(
                _("Colonne « Article » introuvable. Colonnes reconnues : %s", ", ".join(TEMPLATE_HEADERS))
            )
        return mapping

    def action_import(self):
        self.ensure_one()
        rows = self._read_rows()
        mapping = self._map_headers(rows[0])
        Account = self.env["account.analytic.account"].sudo()
        Line = self.env["cm.budget.line"]
        plan = Line._cm_plan()
        stats = dict.fromkeys(("articles_new", "lines_new", "lines_upd"), 0)
        warnings = []
        for line_number, row in enumerate(rows[1:], start=2):

            def cell(column, row=row):
                index = mapping.get(column)
                if index is None or index >= len(row) or row[index] is None:
                    return None
                return row[index]

            code = str(cell("code") or "").strip()
            if isinstance(cell("code"), float) and cell("code").is_integer():
                code = str(int(cell("code")))
            if not code:
                warnings.append(_("Ligne %s : article vide, ignorée.", line_number))
                continue
            label = str(cell("label") or "").strip()
            year = self.year
            if cell("year"):
                try:
                    year = int(float(cell("year")))
                except ValueError:
                    warnings.append(_("Ligne %s : exercice illisible, %s utilisé.", line_number, self.year))
            account = Account.search([("plan_id", "=", plan.id), ("code", "=", code)], limit=1)
            if not account:
                account = Account.create({"name": label or code, "code": code, "plan_id": plan.id})
                stats["articles_new"] += 1
            elif label and account.name != label:
                account.name = label
            values = {
                "amount_initial": to_amount(cell("initial")),
                "amount_mb1": to_amount(cell("mb1")),
                "amount_mb2": to_amount(cell("mb2")),
            }
            line = Line.search(
                [("account_id", "=", account.id), ("year", "=", year),
                 ("company_id", "=", self.env.company.id)], limit=1
            )
            if line:
                line.write(values)
                stats["lines_upd"] += 1
            else:
                Line.create(dict(values, account_id=account.id, year=year))
                stats["lines_new"] += 1
        lines = [
            _("Articles créés : %s", stats["articles_new"]),
            _("Budgets créés : %s", stats["lines_new"]),
            _("Budgets mis à jour : %s", stats["lines_upd"]),
        ] + warnings
        self.write({"state": "done", "result": "\n".join(lines)})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_template(self):
        """Modèle Excel : une ligne par article budgétaire."""
        import openpyxl

        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = f"Budget {self.year}"
        sheet.append(TEMPLATE_HEADERS)
        sheet.append(["137/125-06", "Maintenance des installations de sécurité", 20000, 0, 1500])
        sheet.append(["137/125-48", "Entretien des ascenseurs", 18000, 2000, 0])
        for column, width in zip("ABCDE", (16, 48, 16, 12, 12)):
            sheet.column_dimensions[column].width = width
        buffer = io.BytesIO()
        workbook.save(buffer)
        self.template_file = base64.b64encode(buffer.getvalue())
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/template_file/modele_budget.xlsx?download=true",
            "target": "self",
        }

    def action_open_budget(self):
        return self.env["ir.actions.act_window"]._for_xml_id("conformite_maintenance.cm_budget_line_action")
