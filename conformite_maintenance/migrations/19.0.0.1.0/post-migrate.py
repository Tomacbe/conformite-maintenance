# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""19.0.0.1.0 : volet Maintenance.

- les anciens « contrats » d'équipement deviennent des contrats de maintenance ;
- les centrales de détection et les ascenseurs exigent une ligne téléphonique.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["cm.contract"]._cm_migrate_legacy_contracts()
    for xmlid in ("category_fire_detection", "category_lift"):
        category = env.ref(f"conformite_maintenance.{xmlid}", raise_if_not_found=False)
        if category:
            category.cm_requires_line = True
