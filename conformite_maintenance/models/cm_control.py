# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CmControl(models.Model):
    """Intervention : une visite prévue ou réalisée sur un contrôle, avec sa preuve."""

    _name = "cm.control"
    _description = "Intervention"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(string="Référence", default="/", readonly=True, copy=False)
    element_id = fields.Many2one(
        "cm.element", string="Contrôle", required=True, index=True, ondelete="cascade"
    )
    building_id = fields.Many2one(related="element_id.building_id", store=True, index=True)
    equipment_id = fields.Many2one(related="element_id.equipment_id", store=True)
    control_type_id = fields.Many2one(related="element_id.control_type_id", store=True)
    company_id = fields.Many2one(related="element_id.company_id", store=True)
    performed_by = fields.Selection(related="control_type_id.performed_by")

    state = fields.Selection(
        [
            ("proposed", "À valider"),
            ("planned", "Prévu"),
            ("done", "Réalisé"),
            ("cancel", "Annulé"),
        ],
        string="État",
        default="planned",
        required=True,
        tracking=True,
        copy=False,
    )
    date = fields.Date(
        string="Date de l'intervention",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    report_date = fields.Date(string="Rapport reçu le")
    provider_id = fields.Many2one("res.partner", string="Prestataire / organisme", tracking=True)
    provider_role_ids = fields.Many2many(
        related="provider_id.cm_role_ids", string="Type de contact"
    )
    user_id = fields.Many2one(
        "res.users", string="Intervenant interne", default=lambda self: self.env.user
    )
    result = fields.Selection(
        [("ok", "Conforme"), ("remarks", "Conforme avec remarques"), ("ko", "Non conforme")],
        string="Résultat",
        tracking=True,
    )
    valid_until = fields.Date(
        string="Valide jusqu'au",
        compute="_compute_valid_until",
        store=True,
        readonly=False,
        tracking=True,
        help="Date de l'intervention + périodicité du type de contrôle. Calculée, mais modifiable.",
    )
    note = fields.Html(string="Note")
    checklist_line_ids = fields.One2many(
        "cm.control.checklist.line", "control_id", string="Points à vérifier", copy=True
    )
    checklist_progress = fields.Char(compute="_compute_checklist", string="Avancement")
    nok_count = fields.Integer(compute="_compute_checklist", string="Points non conformes")
    remark_ids = fields.One2many("cm.remark", "control_id", string="Remarques")
    remark_count = fields.Integer(compute="_compute_remark_count")

    report_upload = fields.Binary(
        string="Déposer le rapport",
        compute="_compute_report_upload",
        inverse="_inverse_report_upload",
        help="Le fichier est joint à la discussion de l'intervention et devient la preuve.",
    )
    report_upload_name = fields.Char(copy=False)

    source = fields.Selection(
        [("manual", "Saisie"), ("paperless", "Paperless")], default="manual", readonly=True
    )
    paperless_document_id = fields.Integer(string="Document Paperless", copy=False)
    paperless_task_id = fields.Char(copy=False)
    paperless_url = fields.Char(compute="_compute_paperless_url", string="Lien Paperless")
    paperless_doc_ids = fields.One2many(
        "cm.paperless.document", "control_id", string="Documents Paperless"
    )
    paperless_pick_id = fields.Many2one(
        "cm.paperless.document",
        string="Document Paperless importé",
        compute="_compute_paperless_pick",
        inverse="_inverse_paperless_pick",
        domain="[('building_id', '=', building_id), ('state', '!=', 'linked')]",
        help="Choisir un document déjà importé de Paperless comme preuve, au lieu de "
        "déposer un fichier.",
    )

    @api.depends("date", "control_type_id.periodicity", "control_type_id.periodicity_unit")
    def _compute_valid_until(self):
        for control in self:
            control.valid_until = (
                control.control_type_id._add_period(control.date)
                if control.control_type_id
                else False
            )

    def _compute_paperless_pick(self):
        self.paperless_pick_id = False

    def _inverse_paperless_pick(self):
        for control in self.filtered("paperless_pick_id"):
            control.paperless_pick_id._cm_attach_to(control)

    def _compute_report_upload(self):
        self.report_upload = False

    def _inverse_report_upload(self):
        for control in self.filtered("report_upload"):
            name = control.report_upload_name or f"{control.name}.pdf"
            attachment = self.env["ir.attachment"].create(
                {
                    "name": name,
                    "datas": control.report_upload,
                    "res_model": control._name,
                    "res_id": control.id,
                }
            )
            control.message_post(
                body=_("Rapport déposé : %s", name), attachment_ids=attachment.ids
            )
            control._message_set_main_attachment_id(attachment, force=True)

    @api.depends("checklist_line_ids.answer", "checklist_line_ids.display_type")
    def _compute_checklist(self):
        for control in self:
            points = control.checklist_line_ids.filtered(lambda line: not line.display_type)
            answered = points.filtered("answer")
            control.checklist_progress = f"{len(answered)} / {len(points)}" if points else ""
            control.nok_count = len(points.filtered(lambda line: line.answer == "nok"))

    @api.depends("remark_ids")
    def _compute_remark_count(self):
        for control in self:
            control.remark_count = len(control.remark_ids)

    def _compute_paperless_url(self):
        base = (
            self.env["ir.config_parameter"].sudo().get_param("conformite_maintenance.paperless_url")
            or ""
        ).rstrip("/")
        for control in self:
            control.paperless_url = (
                f"{base}/documents/{control.paperless_document_id}/details"
                if base and control.paperless_document_id
                else False
            )

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = sequence.next_by_code("cm.control") or "/"
            if not vals.get("checklist_line_ids") and vals.get("element_id"):
                template = (
                    self.env["cm.element"].browse(vals["element_id"]).control_type_id.checklist_template_id
                )
                if template:
                    vals["checklist_line_ids"] = template._prepare_control_lines()
        controls = super().create(vals_list)
        controls.filtered(lambda c: c.state == "done")._cm_after_done()
        return controls

    def write(self, vals):
        before = {control.id: control.state for control in self} if "state" in vals else {}
        res = super().write(vals)
        if before:
            self.filtered(
                lambda c: c.state == "done" and before.get(c.id) != "done"
            )._cm_after_done()
        return res

    @api.onchange("element_id")
    def _onchange_element_id(self):
        template = self.element_id.control_type_id.checklist_template_id
        if template and not self.checklist_line_ids:
            self.checklist_line_ids = template._prepare_control_lines()

    # ------------------------------------------------------------------
    # Circuit
    # ------------------------------------------------------------------
    def action_done(self):
        """Bouton « Terminer » : vérifie la check-list puis passe en réalisé."""
        for control in self.filtered(lambda c: c.state != "done"):
            points = control.checklist_line_ids.filtered(lambda line: not line.display_type)
            missing = points.filtered(lambda line: line.required and not line.answer)
            if missing:
                raise UserError(
                    _(
                        "Répondez aux points obligatoires avant de terminer l'intervention :\n%s",
                        "\n".join(f"- {line.name}" for line in missing),
                    )
                )
            control.state = "done"
        return True

    def _cm_after_done(self):
        """Ce qui suit un contrôle réalisé, que l'état soit changé par bouton ou à la main."""
        for control in self:
            points = control.checklist_line_ids.filtered(lambda line: not line.display_type)
            noks = points.filtered(lambda line: line.answer == "nok" and not line.remark_id)
            for line in noks:
                line.remark_id = self.env["cm.remark"].create(
                    {
                        "name": line.name,
                        "description": line.comment,
                        "control_id": control.id,
                        "element_id": control.element_id.id,
                    }
                )
            if not control.result:
                has_nok = bool(points.filtered(lambda line: line.answer == "nok"))
                control.result = "remarks" if has_nok else "ok"
            control._cm_plan_next()

    def _cm_plan_next(self):
        """Prévoit le contrôle suivant à la date de fin de validité."""
        self.ensure_one()
        if not self.valid_until or self.element_id.control_ids.filtered(
            lambda c: c.state == "planned"
        ):
            return
        self.create(
            {
                "element_id": self.element_id.id,
                "date": self.valid_until,
                "state": "planned",
                "provider_id": self.provider_id.id,
            }
        )

    @api.model
    def cm_action_new(self, element_id=False):
        """Fenêtre « Enregistrer une prestation et sa preuve » (maquette)."""
        context = {"default_state": "done"}
        if element_id:
            context["default_element_id"] = element_id
        return {
            "type": "ir.actions.act_window",
            "name": _("Enregistrer une intervention et sa preuve"),
            "res_model": "cm.control",
            "view_mode": "form",
            "views": [(self.env.ref("conformite_maintenance.cm_control_view_form_dialog").id, "form")],
            "target": "new",
            "context": context,
        }

    def action_cancel(self):
        self.write({"state": "cancel"})
        return True

    def action_reset(self):
        self.write({"state": "planned"})
        return True

    def action_send_to_paperless(self):
        self.ensure_one()
        attachment = self.message_main_attachment_id
        if not attachment:
            raise UserError(_("Joignez d'abord le rapport (PDF) dans la discussion."))
        self.env["cm.paperless"]._upload_control(self, attachment)
        self.message_post(body=_("Rapport envoyé vers Paperless."))
        return True

    def action_open_remarks(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "conformite_maintenance.cm_remark_action"
        )
        action["domain"] = [("control_id", "=", self.id)]
        action["context"] = {"default_control_id": self.id, "default_element_id": self.element_id.id}
        return action
