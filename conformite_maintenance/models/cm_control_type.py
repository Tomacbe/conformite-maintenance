# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class CmControlType(models.Model):
    """Type de contrôle : l'obligation à respecter (périodicité, cible, check-list)."""

    _name = "cm.control.type"
    _description = "Type de contrôle"
    _order = "sequence, code"

    name = fields.Char(string="Type de contrôle", required=True, translate=True)
    code = fields.Char(required=True, help="Code court, repris dans le tableau et dans Paperless.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    target = fields.Selection(
        [("building", "Bâtiment"), ("equipment", "Équipement")],
        string="Vise",
        required=True,
        default="building",
    )
    equipment_category_ids = fields.Many2many(
        "maintenance.equipment.category",
        "cm_control_type_equipment_category_rel",
        "control_type_id",
        "category_id",
        string="Catégories d'équipement",
        help="Un contrôle est créé pour chaque équipement de ces catégories.",
    )
    periodicity = fields.Integer(
        string="Périodicité",
        default=1,
        help="0 = sans échéance (la preuve reste valable tant qu'elle n'est pas remplacée).",
    )
    periodicity_unit = fields.Selection(
        [("month", "mois"), ("year", "an(s)")], string="Unité", required=True, default="year"
    )
    alert_days = fields.Integer(
        string="Alerte (jours avant)",
        default=60,
        help="Le contrôle passe en « expire bientôt » ce nombre de jours avant la fin de validité.",
    )
    in_fire_file = fields.Boolean(
        string="Dans le dossier pompier",
        default=True,
        help="Décocher pour un entretien suivi pour la maintenance mais pas présenté aux pompiers.",
    )
    performed_by = fields.Selection(
        [
            ("approved", "Organisme agréé"),
            ("provider", "Prestataire"),
            ("internal", "Interne"),
        ],
        string="Réalisé par",
        default="provider",
    )
    checklist_template_id = fields.Many2one(
        "cm.checklist.template",
        string="Check-list (points à vérifier)",
        help="Copiée sur chaque nouvelle intervention de ce type.",
    )
    description = fields.Html(string="Base légale et consignes")
    element_ids = fields.One2many("cm.element", "control_type_id", string="Éléments")
    element_count = fields.Integer(compute="_compute_element_count", string="Nombre de contrôles")

    _code_unique = models.Constraint("UNIQUE(code)", "Ce code est déjà utilisé.")
    _periodicity_positive = models.Constraint(
        "CHECK(periodicity >= 0)", "La périodicité ne peut pas être négative."
    )

    @api.depends("element_ids")
    def _compute_element_count(self):
        data = {
            control_type.id: count
            for control_type, count in self.env["cm.element"]._read_group(
                [("control_type_id", "in", self.ids)], ["control_type_id"], ["__count"]
            )
        }
        for control_type in self:
            control_type.element_count = data.get(control_type.id, 0)

    @api.depends("code", "name")
    def _compute_display_name(self):
        for control_type in self:
            control_type.display_name = f"{control_type.code} · {control_type.name}"

    @api.model
    def _search_display_name(self, operator, value):
        if operator in ("ilike", "like", "=", "=ilike") and value:
            return ["|", ("code", operator, value), ("name", operator, value)]
        return super()._search_display_name(operator, value)

    def _add_period(self, date):
        """Date de fin de validité d'une preuve datée ``date``."""
        self.ensure_one()
        if not date or not self.periodicity:
            return False
        if self.periodicity_unit == "month":
            return date + relativedelta(months=self.periodicity)
        return date + relativedelta(years=self.periodicity)

    @property
    def periodicity_label(self):
        if not self.periodicity:
            return "sans échéance"
        unit = dict(self._fields["periodicity_unit"].selection)[self.periodicity_unit]
        return f"{self.periodicity} {unit}"

    def action_open_elements(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "conformite_maintenance.cm_element_action"
        )
        action["domain"] = [("control_type_id", "=", self.id)]
        action["context"] = {"default_control_type_id": self.id}
        return action
