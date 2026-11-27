# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Arrivée directe sur l'app à la connexion (action d'accueil des utilisateurs)."""
from odoo import api, fields, models

HOME_PARAM = "conformite_maintenance.home_on_login"
HOME_ACTION = "conformite_maintenance.cm_matrix_action"


class ResUsers(models.Model):
    _inherit = "res.users"

    cm_matrix_prefs = fields.Json(
        string="Vue du tableau de conformité",
        help="Colonnes et filtres choisis par l'utilisateur sur le tableau de conformité.",
    )

    @api.model
    def _cm_home_enabled(self):
        value = self.env["ir.config_parameter"].sudo().get_param(HOME_PARAM, "True")
        return value not in ("", "False", "0")

    def _cm_apply_home_action(self, force=False):
        """Donne le tableau de conformité comme page d'accueil aux utilisateurs de l'app.

        Sans ``force``, on ne touche pas à un utilisateur qui a déjà choisi
        une autre page d'accueil.
        """
        action = self.env.ref(HOME_ACTION, raise_if_not_found=False)
        group = self.env.ref("conformite_maintenance.group_cm_user", raise_if_not_found=False)
        if not action or not group:
            return self.browse()
        users = self.sudo().filtered(
            lambda u: not u.share and group in u.all_group_ids and (force or not u.action_id)
        )
        users.write({"action_id": action.id})
        return users

    @api.model
    def _cm_init_home_action(self):
        """Appelé à l'installation et à chaque mise à jour du module."""
        if self._cm_home_enabled():
            self.with_context(active_test=True).search([("share", "=", False)])._cm_apply_home_action()

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if self._cm_home_enabled():
            users._cm_apply_home_action()
        return users

    def write(self, vals):
        res = super().write(vals)
        if "group_ids" in vals and self._cm_home_enabled() and not self.env.context.get("cm_no_home"):
            self.with_context(cm_no_home=True)._cm_apply_home_action()
        return res
