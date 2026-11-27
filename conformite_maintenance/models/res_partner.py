# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class CmPartnerRole(models.Model):
    """Caractéristique d'un contact pour l'app : organisme de contrôle, prestataire…"""

    _name = "cm.partner.role"
    _description = "Type de contact (conformité)"
    _order = "sequence, name"

    name = fields.Char(string="Type", required=True, translate=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(
        string="Description",
        translate=True,
        help="Ce que recouvre ce type de contact (affiché en aide dans les fiches).",
    )
    color = fields.Integer(string="Couleur")
    is_control_body = fields.Boolean(
        string="Organisme de contrôle",
        help="Coché : les contacts de ce type sont proposés en premier comme organismes "
        "pour les contrôles réglementaires.",
    )
    active = fields.Boolean(default=True)
    partner_ids = fields.Many2many(
        "res.partner",
        "cm_partner_role_rel",
        "role_id",
        "partner_id",
        string="Contacts",
    )
    partner_count = fields.Integer(compute="_compute_partner_count", string="Nombre de contacts")

    _name_unique = models.Constraint("UNIQUE(name)", "Ce type de contact existe déjà.")

    def _compute_partner_count(self):
        for role in self:
            role.partner_count = len(role.partner_ids)

    def action_open_partners(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "conformite_maintenance.cm_partner_action"
        )
        action["domain"] = [("cm_role_ids", "in", self.ids)]
        action["context"] = {"default_cm_role_ids": [(6, 0, self.ids)]}
        action["name"] = self.name
        return action


class ResPartner(models.Model):
    _inherit = "res.partner"

    cm_role_ids = fields.Many2many(
        "cm.partner.role",
        "cm_partner_role_rel",
        "partner_id",
        "role_id",
        string="Type de contact",
        help="Rôle du contact dans la conformité des bâtiments : organisme de contrôle, "
        "prestataire de maintenance, zone de secours…",
    )
    cm_description = fields.Text(
        string="Description (conformité)",
        help="Agréments, domaines contrôlés, zone d'intervention, n° de contrat, "
        "personne de contact…",
    )
    cm_is_control_body = fields.Boolean(
        string="Organisme de contrôle",
        compute="_compute_cm_is_control_body",
        search="_search_cm_is_control_body",
    )
    cm_paperless_correspondent_id = fields.Integer(
        string="Correspondant Paperless (n°)",
        copy=False,
        index=True,
        help="Correspondant Paperless lié à ce contact (rempli par « Envoyer les listes à "
        "Paperless » ou au premier rattachement).",
    )
    cm_control_count = fields.Integer(
        compute="_compute_cm_control_count", string="Interventions réalisées"
    )

    def _compute_cm_is_control_body(self):
        for partner in self:
            partner.cm_is_control_body = any(partner.cm_role_ids.mapped("is_control_body"))

    def _search_cm_is_control_body(self, operator, value):
        if operator != "in":
            return NotImplemented
        domain = [("cm_role_ids.is_control_body", "=", True)]
        if True in value and False in value:
            return []
        return domain if True in value else ["!", *domain]

    def _compute_cm_control_count(self):
        Control = self.env["cm.control"]
        if not Control.has_access("read"):
            self.cm_control_count = 0
            return
        counts = {
            partner.id: count
            for partner, count in Control._read_group(
                [("provider_id", "in", self.ids)], ["provider_id"], ["__count"]
            )
        }
        for partner in self:
            partner.cm_control_count = counts.get(partner.id, 0)

    def action_cm_open_controls(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "conformite_maintenance.cm_control_action"
        )
        action["domain"] = [("provider_id", "=", self.id)]
        action["context"] = {"default_provider_id": self.id}
        return action
