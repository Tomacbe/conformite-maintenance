# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class ReportFireFile(models.AbstractModel):
    _name = "report.conformite_maintenance.report_fire_file"
    _description = "Dossier pompier : page de garde et sommaire"

    @api.model
    def _get_report_values(self, docids, data=None):
        buildings = self.env["cm.building"].browse(docids)
        pages = (data or {}).get("pages") or {}
        content = {}
        for building in buildings:
            lines, not_applicable = building._cm_fire_file_lines()
            applicable = [line for line in lines]
            content[building.id] = {
                "lines": lines,
                "not_applicable": not_applicable,
                "valid_count": len([
                    line for line in applicable if line["element"].state in ("valid", "soon")
                ]),
                "applicable_count": len(applicable),
                "open_remarks": building.remark_ids.filtered(
                    lambda r: r.state != "lifted" and r.element_id.in_fire_file
                ),
            }
        return {
            "doc_ids": docids,
            "doc_model": "cm.building",
            "docs": buildings,
            "content": content,
            "pages": pages,
            "today": fields.Date.context_today(self),
        }


class ReportCollege(models.AbstractModel):
    _name = "report.conformite_maintenance.report_college"
    _description = "Rapport de conformité au collège communal"

    @api.model
    def _get_report_values(self, docids, data=None):
        reports = self.env["cm.college.report"].browse(docids)
        for report in reports.filtered(lambda r: not (r.snapshot_start_id and r.snapshot_end_id)):
            report._cm_prepare()
        return {
            "doc_ids": docids,
            "doc_model": "cm.college.report",
            "docs": reports,
            "data_by_report": {report.id: report._cm_report_data() for report in reports},
            "today": fields.Date.context_today(self),
        }
