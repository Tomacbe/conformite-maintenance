# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CmRemarkLift(models.TransientModel):
    _name = "cm.remark.lift"
    _description = "Lever une remarque"

    remark_ids = fields.Many2many("cm.remark", string="Remarques")
    date = fields.Date(string="Levée le", required=True, default=fields.Date.context_today)
    lifted_by = fields.Selection(
        [("internal", "En interne"), ("provider", "Par un prestataire")],
        string="Levée par",
        required=True,
        default="internal",
    )
    user_id = fields.Many2one(
        "res.users", string="Agent", default=lambda self: self.env.user,
        help="Agent communal qui a levé la remarque.",
    )
    partner_id = fields.Many2one("res.partner", string="Prestataire")
    note = fields.Text(string="Ce qui a été fait", required=True)
    attachment_ids = fields.Many2many("ir.attachment", string="Photo, facture, rapport")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        remark_ids = (self.env.context.get("default_remark_ids") or [])
        remarks = self.env["cm.remark"].browse(remark_ids)
        provider = remarks.filtered(lambda r: r.handled_by == "provider").provider_id[:1]
        if provider:
            values.setdefault("lifted_by", "provider")
            values.setdefault("partner_id", provider.id)
        return values

    def _cm_who(self):
        self.ensure_one()
        if self.lifted_by == "provider":
            return self.partner_id.name or _("prestataire non précisé")
        return self.user_id.name or self.env.user.name

    def action_confirm(self):
        self.ensure_one()
        if not (self.note or "").strip():
            raise UserError(_("Indiquez ce qui a été fait."))
        if self.lifted_by == "provider" and not self.partner_id:
            raise UserError(_("Indiquez le prestataire qui a levé la remarque."))
        who = self._cm_who()
        date = self.date.strftime("%d/%m/%Y")
        for remark in self.remark_ids:
            attachments = self.attachment_ids.copy({"res_model": "cm.remark", "res_id": remark.id})
            remark.with_context(cm_lifting=True).write(
                {
                    "state": "lifted",
                    "lifted_date": self.date,
                    "lift_note": self.note,
                    "lifted_by": who,
                }
            )
            body = Markup("<p><b>%s</b></p><p>%s</p><p>%s</p>") % (
                _("Remarque levée le %(date)s par %(who)s", date=date, who=who),
                _("Ce qui a été fait :"),
                self.note,
            )
            remark.message_post(body=body, attachment_ids=attachments.ids)
            # Trace aussi dans la discussion de l'intervention qui avait relevé la remarque.
            if remark.control_id:
                remark.control_id.message_post(
                    body=Markup("<p>%s</p><p>%s</p>") % (
                        _("Remarque « %(name)s » levée le %(date)s par %(who)s.",
                          name=remark.name, date=date, who=who),
                        self.note,
                    )
                )
        return {"type": "ir.actions.act_window_close"}
