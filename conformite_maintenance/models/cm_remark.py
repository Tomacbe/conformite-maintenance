# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CmRemark(models.Model):
    """Remarque à lever (rapport de contrôle, visite de la zone de secours, check-list)."""

    _name = "cm.remark"
    _description = "Remarque à lever"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "deadline, priority desc, id"

    name = fields.Char(string="Remarque", required=True, tracking=True)
    description = fields.Text()
    element_id = fields.Many2one(
        "cm.element", string="Contrôle", required=True, index=True, ondelete="cascade"
    )
    control_id = fields.Many2one("cm.control", string="Intervention d'origine", index=True)
    inspector_id = fields.Many2one(
        "res.partner",
        string="Prestataire du contrôle",
        compute="_compute_inspector_id",
        store=True,
        readonly=False,
        index=True,
        tracking=True,
        help="Société qui a fait le contrôle et émis la remarque (repris de l'intervention).",
    )
    building_id = fields.Many2one(related="element_id.building_id", store=True, index=True)
    equipment_id = fields.Many2one(
        related="element_id.equipment_id", store=True, index=True, string="Équipement"
    )
    control_date = fields.Date(related="control_id.date", string="Date du contrôle")
    control_type_id = fields.Many2one(related="element_id.control_type_id", store=True)
    company_id = fields.Many2one(related="element_id.company_id", store=True)
    priority = fields.Selection(
        [("0", "Mineure"), ("1", "Majeure")], string="Gravité", default="0", tracking=True
    )
    state = fields.Selection(
        [
            ("todo", "À traiter"),
            ("planned", "Planifiée"),
            ("in_progress", "En cours"),
            ("lifted", "Levée"),
        ],
        string="État",
        default="todo",
        required=True,
        tracking=True,
        group_expand="_group_expand_states",
    )
    deadline = fields.Date(string="À lever pour", tracking=True)
    handled_by = fields.Selection(
        [("provider", "Prestataire"), ("internal", "Interne")], string="Traitée par", default="internal"
    )
    provider_id = fields.Many2one("res.partner", string="Prestataire chargé de lever")
    user_id = fields.Many2one("res.users", string="Responsable", default=lambda self: self.env.user)
    currency_id = fields.Many2one(related="company_id.currency_id")
    estimated_cost = fields.Monetary(string="Coût estimé")
    lifted_date = fields.Date(string="Levée le", readonly=True, tracking=True)
    lift_note = fields.Text(string="Ce qui a été fait", readonly=True)
    lifted_by = fields.Char(string="Levée par", readonly=True, tracking=True)
    is_late = fields.Boolean(compute="_compute_is_late", search="_search_is_late")

    @api.depends("control_id.provider_id")
    def _compute_inspector_id(self):
        for remark in self:
            remark.inspector_id = remark.control_id.provider_id or remark.inspector_id

    @api.model
    def _group_expand_states(self, states, domain):
        return [key for key, _label in self._fields["state"].selection]

    def _compute_is_late(self):
        today = fields.Date.context_today(self)
        for remark in self:
            remark.is_late = bool(
                remark.state != "lifted" and remark.deadline and remark.deadline < today
            )

    def _search_is_late(self, operator, value):
        if operator == "in":
            positive = True in value
            if positive and False in value:
                return []
        elif operator in ("=", "!=") and isinstance(value, bool):
            positive = (operator == "=") == value
        else:
            return NotImplemented
        today = fields.Date.context_today(self)
        domain = [("state", "!=", "lifted"), ("deadline", "<", today)]
        return domain if positive else ["!", "&"] + domain

    def write(self, vals):
        if vals.get("state") == "lifted" and not self.env.context.get("cm_lifting"):
            raise UserError(_("Utilisez le bouton « Lever » : une justification est exigée."))
        return super().write(vals)

    def action_lift(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Lever la remarque"),
            "res_model": "cm.remark.lift",
            "view_mode": "form",
            "target": "new",
            "context": {"default_remark_ids": self.ids},
        }

    def action_reopen(self):
        self.with_context(cm_lifting=True).write(
            {"state": "todo", "lifted_date": False, "lift_note": False}
        )
        return True
