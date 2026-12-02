# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""19.0.0.1.2 : le bâtiment n'est plus écrit dans le nom de l'équipement.

« Portes RF · Maison communale » devient « Portes RF » : le bâtiment est ajouté
automatiquement à l'affichage.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["maintenance.equipment"]._cm_strip_building_from_names()
