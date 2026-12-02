# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""19.0.0.1.3 : icônes des équipements (façon Home Assistant), données par la catégorie."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["maintenance.equipment.category"]._cm_set_default_icons()
