# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .cm_building import STATE_SELECTION


class CmElement(models.Model):
    """Contrôle : un type de contrôle appliqué à un bâtiment ou à un équipement.

    Nom technique historique « cm.element » (ex « élément déclaratif »).
    """

    _name = "cm.element"
    _description = "Contrôle"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "building_id, sequence, equipment_id"

    name = fields.Char(
        string="Contrôle",
        compute="_compute_name",
        store=True,
        readonly=False,
        tracking=True,
        help="Proposé à partir du type de contrôle et de l'équipement ; modifiable.",
    )
    building_id = fields.Many2one(
        "cm.building", string="Bâtiment", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="building_id.company_id", store=True)
    equipment_id = fields.Many2one(
        "maintenance.equipment",
        string="Équipement",
        index=True,
        ondelete="cascade",
        domain="[('building_id', '=', building_id)]",
    )
    control_type_id = fields.Many2one(
        "cm.control.type", string="Type de contrôle", required=True, index=True, ondelete="restrict"
    )
    sequence = fields.Integer(related="control_type_id.sequence", store=True)
    type_name = fields.Char(related="control_type_id.name", string="Nom du type de contrôle")
    target = fields.Selection(related="control_type_id.target", string="Cible")
    in_fire_file = fields.Boolean(related="control_type_id.in_fire_file", store=True)
    quantity = fields.Integer(related="equipment_id.cm_quantity", string="Quantité")
    active = fields.Boolean(default=True)

    not_applicable = fields.Boolean(string="Non applicable", tracking=True)
    manual_state = fields.Selection(
        [s for s in STATE_SELECTION if s[0] != "na"],
        string="Statut forcé",
        tracking=True,
        help="Vide = statut calculé à partir de la dernière intervention et de la périodicité.",
    )
    manual_note = fields.Char(string="Raison du statut forcé", tracking=True)
    na_reason = fields.Text(string="Justification (n.a.)", tracking=True)

    control_ids = fields.One2many("cm.control", "element_id", string="Interventions")
    last_control_id = fields.Many2one(
        "cm.control", string="Dernière intervention", compute="_compute_last_control", store=True
    )
    last_control_date = fields.Date(related="last_control_id.date", string="Dernière intervention le")
    last_result = fields.Selection(related="last_control_id.result", string="Résultat")
    valid_until = fields.Date(
        string="Valide jusqu'au", compute="_compute_last_control", store=True
    )
    next_control_id = fields.Many2one(
        "cm.control", string="Prochaine intervention prévue", compute="_compute_next_control"
    )
    state = fields.Selection(
        STATE_SELECTION, string="État", compute="_compute_state", store=True, tracking=True
    )
    days_left = fields.Integer(string="Jours restants", compute="_compute_days_left")
    state_label = fields.Char(string="Statut", compute="_compute_days_left")
    target_label = fields.Char(string="Vise", compute="_compute_target_label")
    proof_attachment_id = fields.Many2one(
        related="last_control_id.message_main_attachment_id", string="Preuve"
    )
    last_provider = fields.Char(string="Par", compute="_compute_target_label")
    remark_ids = fields.One2many("cm.remark", "element_id", string="Remarques")
    open_remark_count = fields.Integer(compute="_compute_open_remark_count")

    _element_unique = models.UniqueIndex(
        "(building_id, control_type_id, COALESCE(equipment_id, 0))",
        "Ce contrôle existe déjà pour ce bâtiment ou cet équipement.",
    )

    cm_can_delete = fields.Boolean(compute="_compute_cm_can_delete")

    @api.depends("control_type_id", "equipment_id")
    def _compute_name(self):
        for element in self:
            parts = [element.control_type_id.name, element.equipment_id.name]
            element.name = " · ".join(part for part in parts if part) or False

    @api.depends("name", "control_type_id", "building_id", "equipment_id")
    def _compute_display_name(self):
        for element in self:
            name = element.name or element.control_type_id.name or ""
            if element.equipment_id and element.equipment_id.name not in name:
                name = f"{name} · {element.equipment_id.name}"
            element.display_name = name

    def _compute_cm_can_delete(self):
        allowed = self.env.user.has_group("conformite_maintenance.group_cm_manager")
        for element in self:
            element.cm_can_delete = allowed

    @api.depends("control_ids.state", "control_ids.date", "control_ids.valid_until")
    def _compute_last_control(self):
        for element in self:
            done = element.control_ids.filtered(lambda c: c.state == "done" and c.date)
            last = done.sorted(lambda c: (c.date, c.id))[-1:] if done else done
            element.last_control_id = last
            element.valid_until = last.valid_until if last else False

    def _compute_next_control(self):
        for element in self:
            planned = element.control_ids.filtered(lambda c: c.state == "planned").sorted("date")
            element.next_control_id = planned[:1]

    @api.depends(
        "not_applicable",
        "manual_state",
        "last_control_id",
        "last_control_id.result",
        "valid_until",
        "control_type_id.alert_days",
    )
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for element in self:
            control = element.last_control_id
            if element.not_applicable:
                element.state = "na"
            elif element.manual_state:
                element.state = element.manual_state
            elif not control:
                element.state = "missing"
            elif control.result == "ko":
                element.state = "ko"
            elif not element.valid_until:
                element.state = "valid"
            elif element.valid_until < today:
                element.state = "expired"
            elif element.valid_until <= today + timedelta(days=element.control_type_id.alert_days):
                element.state = "soon"
            else:
                element.state = "valid"

    def _cm_state_at(self, date):
        """État du contrôle à une date passée, reconstitué à partir des interventions.

        Aujourd'hui (ou plus tard) : l'état calculé. Avant : la dernière intervention
        réalisée à cette date et sa validité. « Non applicable » et les statuts forcés
        sont repris tels qu'ils sont aujourd'hui (leur historique n'est pas daté).
        """
        self.ensure_one()
        if date >= fields.Date.context_today(self):
            return self.state, self.valid_until
        if self.not_applicable:
            return "na", False
        if self.manual_state:
            return self.manual_state, self.valid_until
        done = self.control_ids.filtered(
            lambda c: c.state == "done" and c.date and c.date <= date
        ).sorted(lambda c: (c.date, c.id))
        control = done[-1:]
        if not control:
            return "missing", False
        valid_until = control.valid_until
        if control.result == "ko":
            return "ko", valid_until
        if not valid_until:
            return "valid", False
        if valid_until < date:
            return "expired", valid_until
        if valid_until <= date + timedelta(days=self.control_type_id.alert_days):
            return "soon", valid_until
        return "valid", valid_until

    def _compute_days_left(self):
        today = fields.Date.context_today(self)
        labels = {"valid": "OK", "expired": "Exp.", "ko": "NC", "missing": "Manq.", "na": "n.a."}
        for element in self:
            element.days_left = (element.valid_until - today).days if element.valid_until else 0
            label = (
                f"J-{element.days_left}" if element.state == "soon" else labels.get(element.state, "")
            )
            element.state_label = label

    @api.depends("equipment_id", "equipment_id.cm_quantity", "last_control_id")
    def _compute_target_label(self):
        for element in self:
            if element.equipment_id:
                quantity = element.equipment_id.cm_quantity
                element.target_label = element.equipment_id.name + (
                    f" ({quantity})" if quantity > 1 else ""
                )
            else:
                element.target_label = _("Bâtiment")
            control = element.last_control_id
            element.last_provider = (
                control.provider_id.name or control.user_id.name if control else False
            )

    @api.depends("remark_ids.state")
    def _compute_open_remark_count(self):
        for element in self:
            element.open_remark_count = len(
                element.remark_ids.filtered(lambda r: r.state != "lifted")
            )

    @api.constrains("not_applicable", "na_reason")
    def _check_na_reason(self):
        for element in self:
            if element.not_applicable and not (element.na_reason or "").strip():
                raise ValidationError(
                    _("Indiquez pourquoi « %s » ne s'applique pas.", element.display_name)
                )

    @api.constrains("equipment_id", "building_id", "control_type_id")
    def _check_target(self):
        for element in self:
            if element.equipment_id and element.equipment_id.building_id != element.building_id:
                raise ValidationError(_("L'équipement doit appartenir au bâtiment."))
            if element.control_type_id.target == "equipment" and not element.equipment_id:
                raise ValidationError(
                    _("Le type de contrôle « %s » vise un équipement.", element.control_type_id.name)
                )
            if element.control_type_id.target == "building" and element.equipment_id:
                raise ValidationError(
                    _("Le type de contrôle « %s » vise le bâtiment entier.", element.control_type_id.name)
                )

    # ------------------------------------------------------------------
    def cm_set_state(self, state, note=""):
        """Statut choisi à la main depuis la fiche bâtiment (« auto » = recalculé)."""
        if state == "na":
            self.write({"not_applicable": True, "na_reason": note or _("Indiqué non applicable."),
                        "manual_state": False})
        elif state == "auto":
            self.write({"manual_state": False, "manual_note": False, "not_applicable": False})
        else:
            self.write({"manual_state": state, "manual_note": note, "not_applicable": False})
        return True

    # ------------------------------------------------------------------
    def action_new_control(self):
        self.ensure_one()
        return self.env["cm.control"].cm_action_new(self.id)

    def action_open_controls(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "conformite_maintenance.cm_control_action"
        )
        action["domain"] = [("element_id", "=", self.id)]
        action["context"] = {"default_element_id": self.id}
        return action

    # ------------------------------------------------------------------
    @api.model
    def _cron_update_states(self):
        """Recalcule les états (ils dépendent de la date du jour) et prévient le gestionnaire."""
        elements = self.search([("state", "not in", ("na",)), ("valid_until", "!=", False)])
        self.env.add_to_compute(self._fields["state"], elements)
        elements._recompute_recordset(["state"])
        elements.building_id.flush_recordset()
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        if not activity_type:
            return
        for element in elements.filtered(lambda e: e.state in ("soon", "expired")):
            user = element.building_id.manager_id
            if not user or element.activity_ids.filtered(
                lambda a: a.activity_type_id == activity_type
            ):
                continue
            element.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=element.valid_until,
                summary=_("Contrôle à renouveler : %s", element.control_type_id.name),
                user_id=user.id,
            )
