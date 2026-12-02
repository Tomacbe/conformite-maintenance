# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class CmChecklistTemplate(models.Model):
    """Check-list « points à vérifier » attachée à un type de contrôle.

    Lors de la création d'un contrôle, ses lignes sont copiées sur le contrôle
    et remplies (conforme / non conforme / n.a.).
    """

    _name = "cm.checklist.template"
    _description = "Check-list de contrôle (points à vérifier)"
    _order = "name"

    name = fields.Char(string="Check-list", required=True, translate=True)
    active = fields.Boolean(default=True)
    note = fields.Text(string="Consignes")
    line_ids = fields.One2many(
        "cm.checklist.template.line", "template_id", string="Points", copy=True
    )
    control_type_ids = fields.One2many(
        "cm.control.type", "checklist_template_id", string="Types de contrôle"
    )
    point_count = fields.Integer(compute="_compute_point_count", string="Nombre de points")

    @api.depends("line_ids.display_type")
    def _compute_point_count(self):
        for template in self:
            template.point_count = len(template.line_ids.filtered(lambda line: not line.display_type))

    def _prepare_control_lines(self):
        """Valeurs des lignes à créer sur un contrôle."""
        self.ensure_one()
        return [
            fields.Command.create(
                {
                    "sequence": line.sequence,
                    "display_type": line.display_type,
                    "name": line.name,
                    "help": line.help,
                    "required": line.required,
                }
            )
            for line in self.line_ids.sorted("sequence")
        ]


class CmChecklistTemplateLine(models.Model):
    _name = "cm.checklist.template.line"
    _description = "Point de check-list"
    _order = "template_id, sequence, id"

    template_id = fields.Many2one(
        "cm.checklist.template", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    display_type = fields.Selection(
        [("line_section", "Section"), ("line_note", "Note")], default=False
    )
    name = fields.Char(string="Point à vérifier", required=True, translate=True)
    help = fields.Text(string="Aide")
    required = fields.Boolean(
        string="Réponse obligatoire",
        default=True,
        help="L'intervention ne peut être terminée tant que ce point n'a pas de réponse.",
    )


class CmControlChecklistLine(models.Model):
    _name = "cm.control.checklist.line"
    _description = "Point vérifié lors d'une intervention"
    _order = "control_id, sequence, id"

    control_id = fields.Many2one("cm.control", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    display_type = fields.Selection(
        [("line_section", "Section"), ("line_note", "Note")], default=False
    )
    name = fields.Char(string="Point", required=True)
    help = fields.Text(string="Aide")
    required = fields.Boolean(string="Obligatoire", default=True)
    answer = fields.Selection(
        [("ok", "Conforme"), ("nok", "Non conforme"), ("na", "N.A.")], string="Réponse"
    )
    comment = fields.Char(string="Commentaire")
    remark_id = fields.Many2one("cm.remark", string="Remarque", ondelete="set null")

    @api.model_create_multi
    def create(self, vals_list):
        # Filet de sécurité : un point arrivé sans libellé (colonne en lecture seule
        # non renvoyée par le client) ne doit pas bloquer l'enregistrement.
        for vals in vals_list:
            if not vals.get("name"):
                vals["name"] = "Point à vérifier"
        return super().create(vals_list)
