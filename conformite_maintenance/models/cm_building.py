# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import io
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.pdf import PdfReader, merge_pdf

_logger = logging.getLogger(__name__)

# Gravité des états, du meilleur au pire (sert au tableau et au statut du bâtiment).
STATE_SEVERITY = {"na": 0, "valid": 1, "soon": 2, "missing": 3, "expired": 4, "ko": 5}
STATE_SELECTION = [
    ("valid", "Valide"),
    ("soon", "Expire bientôt"),
    ("expired", "Expirée"),
    ("ko", "Non conforme"),
    ("missing", "Manquante"),
    ("na", "Non applicable"),
]


class CmBuilding(models.Model):
    _name = "cm.building"
    _description = "Bâtiment"
    _inherit = ["mail.thread", "mail.activity.mixin", "image.mixin"]
    _order = "name"

    name = fields.Char(string="Bâtiment", required=True, tracking=True)
    code = fields.Char(index=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    street = fields.Char(string="Rue")
    zip = fields.Char(string="Code postal")
    city = fields.Char(string="Localité")
    section = fields.Char(help="Section de la commune (ex. Genval, Rosières).")
    usage = fields.Char(string="Usage", help="Ex. administration, école, salle, dépôt.")
    profile_id = fields.Many2one(
        "cm.building.profile",
        string="Profil (documents exigés)",
        tracking=True,
        help="Vide = tous les types de contrôle actifs s'appliquent.",
    )
    manager_id = fields.Many2one(
        "res.users", string="Gestionnaire", tracking=True, default=lambda self: self.env.user
    )
    note = fields.Html()

    element_ids = fields.One2many("cm.element", "building_id", string="Contrôles")
    equipment_ids = fields.One2many("maintenance.equipment", "building_id", string="Équipements")
    control_ids = fields.One2many("cm.control", "building_id", string="Interventions")
    remark_ids = fields.One2many("cm.remark", "building_id", string="Remarques")

    element_count = fields.Integer(compute="_compute_counts")
    equipment_count = fields.Integer(compute="_compute_counts")
    control_count = fields.Integer(compute="_compute_counts")
    open_remark_count = fields.Integer(compute="_compute_counts", string="Remarques ouvertes")

    conformity_rate = fields.Integer(
        string="Conformité (%)", compute="_compute_conformity", store=True
    )
    conformity_state = fields.Selection(
        STATE_SELECTION, string="État", compute="_compute_conformity", store=True
    )
    next_due_date = fields.Date(
        string="Prochaine échéance", compute="_compute_conformity", store=True
    )
    address = fields.Char(compute="_compute_address")

    _code_company_unique = models.Constraint(
        "UNIQUE(code, company_id)", "Ce code de bâtiment existe déjà."
    )

    @api.depends("street", "zip", "city")
    def _compute_address(self):
        for building in self:
            town = " ".join(part for part in (building.zip, building.city) if part)
            building.address = ", ".join(part for part in (building.street, town) if part)

    def _compute_counts(self):
        def count(model, domain):
            return {
                building.id: total
                for building, total in self.env[model]._read_group(
                    domain + [("building_id", "in", self.ids)], ["building_id"], ["__count"]
                )
            }

        elements = count("cm.element", [])
        equipments = count("maintenance.equipment", [])
        controls = count("cm.control", [])
        remarks = count("cm.remark", [("state", "!=", "lifted")])
        for building in self:
            building.element_count = elements.get(building.id, 0)
            building.equipment_count = equipments.get(building.id, 0)
            building.control_count = controls.get(building.id, 0)
            building.open_remark_count = remarks.get(building.id, 0)

    @api.depends("element_ids.state", "element_ids.valid_until", "element_ids.active")
    def _compute_conformity(self):
        for building in self:
            elements = building.element_ids.filtered(lambda e: e.active and e.state != "na")
            if not elements:
                building.conformity_rate = 0
                building.conformity_state = "na" if building.element_ids else False
                building.next_due_date = False
                continue
            good = elements.filtered(lambda e: e.state in ("valid", "soon"))
            building.conformity_rate = round(100 * len(good) / len(elements))
            building.conformity_state = max(
                elements.mapped("state"), key=lambda state: STATE_SEVERITY[state]
            )
            dates = [date for date in elements.mapped("valid_until") if date]
            building.next_due_date = min(dates) if dates else False

    # ------------------------------------------------------------------
    # Génération des contrôles (types de contrôle × bâtiment / équipements)
    # ------------------------------------------------------------------
    def _cm_required_types(self):
        self.ensure_one()
        if self.profile_id:
            return self.profile_id.control_type_ids.filtered("active")
        return self.env["cm.control.type"].search([])

    def action_generate_elements(self):
        """Crée les contrôles manquants (jamais de suppression)."""
        Element = self.env["cm.element"]
        vals_list = []
        for building in self:
            existing = {
                (element.control_type_id.id, element.equipment_id.id or False)
                for element in building.with_context(active_test=False).element_ids
            }
            for control_type in building._cm_required_types():
                if control_type.target == "building":
                    keys = [False]
                else:
                    keys = [
                        equipment.id
                        for equipment in building.equipment_ids
                        if equipment.category_id in control_type.equipment_category_ids
                    ]
                for equipment_id in keys:
                    if (control_type.id, equipment_id) in existing:
                        continue
                    existing.add((control_type.id, equipment_id))
                    vals_list.append(
                        {
                            "building_id": building.id,
                            "control_type_id": control_type.id,
                            "equipment_id": equipment_id,
                        }
                    )
        return Element.create(vals_list)

    @api.model_create_multi
    def create(self, vals_list):
        buildings = super().create(vals_list)
        if not self.env.context.get("cm_no_generate"):
            buildings.action_generate_elements()
        return buildings

    def write(self, vals):
        res = super().write(vals)
        if "profile_id" in vals and not self.env.context.get("cm_no_generate"):
            self.action_generate_elements()
        return res

    # ------------------------------------------------------------------
    # Boutons
    # ------------------------------------------------------------------
    def _cm_action(self, xmlid, extra_domain=None):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(xmlid)
        action["domain"] = [("building_id", "=", self.id)] + (extra_domain or [])
        action["context"] = {"default_building_id": self.id}
        return action

    def action_open_elements(self):
        return self._cm_action("conformite_maintenance.cm_element_action")

    def action_open_equipments(self):
        return self._cm_action("conformite_maintenance.cm_equipment_action")

    def action_open_controls(self):
        return self._cm_action("conformite_maintenance.cm_control_action")

    def action_open_remarks(self):
        return self._cm_action("conformite_maintenance.cm_remark_action")

    # ------------------------------------------------------------------
    # Tableau de conformité (client action)
    # ------------------------------------------------------------------
    @api.model
    def cm_get_matrix(self, domain=None):
        """Données du tableau bâtiments × types de contrôle."""
        buildings = self.search(domain or [])
        elements = self.env["cm.element"].search([("building_id", "in", buildings.ids)])
        types = elements.control_type_id.sorted(lambda t: (t.sequence, t.code))
        today = fields.Date.context_today(self)
        cells = {}
        for element in elements:
            cells.setdefault((element.building_id.id, element.control_type_id.id), []).append(
                element
            )
        rows = []
        totals = dict.fromkeys(STATE_SEVERITY, 0)
        for building in buildings:
            row_cells = []
            for control_type in types:
                group = cells.get((building.id, control_type.id))
                if not group:
                    row_cells.append({"type_id": control_type.id, "state": "none", "label": ""})
                    continue
                applicable = [e for e in group if e.state != "na"] or group
                worst = max(applicable, key=lambda e: STATE_SEVERITY[e.state])
                state = worst.state
                label = {
                    "valid": "OK",
                    "expired": "Exp.",
                    "ko": "NC",
                    "missing": "Manq.",
                    "na": "n.a.",
                }.get(state, "")
                if state == "soon":
                    label = f"J-{(worst.valid_until - today).days}"
                for element in group:
                    totals[element.state] += 1
                row_cells.append(
                    {
                        "type_id": control_type.id,
                        "state": state,
                        "label": label,
                        "count": len(group),
                        "title": f"{control_type.name} · "
                        f"{dict(STATE_SELECTION)[state]}"
                        + (
                            f" · valide jusqu'au {worst.valid_until.strftime('%d/%m/%Y')}"
                            if worst.valid_until
                            else ""
                        )
                        + (f" · {len(group)} contrôles" if len(group) > 1 else ""),
                    }
                )
            rows.append(
                {
                    "id": building.id,
                    "section": building.section or "",
                    "name": building.name,
                    "address": building.address or building.section or "",
                    "rate": building.conformity_rate,
                    "state": building.conformity_state or "none",
                    "remarks": building.open_remark_count,
                    "cells": row_cells,
                }
            )
        rows.sort(key=lambda r: (-STATE_SEVERITY.get(r["state"], 0), r["name"]))
        return {
            "types": [{"id": t.id, "code": t.code, "name": t.name} for t in types],
            "prefs": self.env.user.sudo().cm_matrix_prefs or {},
            "rows": rows,
            "totals": totals,
            "building_count": len(buildings),
            "compliant_count": len(buildings.filtered(lambda b: b.conformity_rate == 100)),
            "open_remarks": self.env["cm.remark"].search_count(
                [("building_id", "in", buildings.ids), ("state", "!=", "lifted")]
            ),
            "sections": sorted({b.section for b in buildings if b.section}),
            "due": self.cm_get_due(),
            "proposed": [
                {
                    "id": control.id,
                    "name": control.name,
                    "type": control.control_type_id.name,
                    "building": control.building_id.name,
                    "date": control.date.strftime("%d/%m/%Y"),
                }
                for control in self.env["cm.control"].search(
                    [("state", "=", "proposed")], order="date desc", limit=6
                )
            ],
            "proposed_count": self.env["cm.control"].search_count([("state", "=", "proposed")]),
        }

    @api.model
    def _cm_load_demo_controls(self):
        """Quelques contrôles réalisés pour les données de démonstration."""
        today = fields.Date.context_today(self)
        building = self.env.ref("conformite_maintenance.demo_building_mc", raise_if_not_found=False)
        if not building:
            return
        plan = {
            "RGIE": (-1200, "ok", False),
            "ÉVAC": (-200, "ok", False),
            "VISITE": (-900, "remarks", False),
            "EXT": (-300, "ok", "conformite_maintenance.demo_provider_extinctor"),
            "ASC": (-160, "ok", "conformite_maintenance.demo_provider_lift"),
        }
        for element in building.element_ids:
            code = element.control_type_id.code
            if code == "GAZ":
                element.write({"not_applicable": True, "na_reason": "Bâtiment chauffé au mazout."})
            if code not in plan:
                continue
            days, result, provider = plan[code]
            control = self.env["cm.control"].create(
                {
                    "element_id": element.id,
                    "date": today + timedelta(days=days),
                    "result": result,
                    "provider_id": provider and self.env.ref(provider).id,
                }
            )
            for line in control.checklist_line_ids.filtered(lambda line: not line.display_type):
                line.answer = "ok"
            control.action_done()
        visit = building.element_ids.filtered(lambda e: e.control_type_id.code == "VISITE")
        if visit:
            self.env["cm.remark"].create(
                {
                    "name": "Dégager le couloir d'évacuation du rez-de-chaussée",
                    "element_id": visit[0].id,
                    "control_id": visit[0].last_control_id.id,
                    "priority": "1",
                    "deadline": today + timedelta(days=30),
                }
            )

    # ------------------------------------------------------------------
    # Dossier pompier
    # ------------------------------------------------------------------
    def _cm_fire_file_lines(self):
        """Lignes du sommaire : un élément « dossier pompier » par ligne."""
        self.ensure_one()
        elements = self.element_ids.filtered(lambda e: e.active and e.in_fire_file).sorted(
            lambda e: (e.control_type_id.sequence, e.control_type_id.code, e.equipment_id.name or "")
        )
        lines, annex = [], 0
        for element in elements.filtered(lambda e: e.state != "na"):
            control = element.last_control_id
            source = False
            if control:
                attachment = control.message_main_attachment_id
                if attachment and attachment.mimetype == "application/pdf":
                    source = "attachment"
                elif control.checklist_line_ids:
                    source = "checklist"
            if source:
                annex += 1
            lines.append(
                {
                    "element": element,
                    "control": control,
                    "annex": f"A{annex}" if source else "",
                    "source": source,
                }
            )
        not_applicable = elements.filtered(lambda e: e.state == "na")
        return lines, not_applicable

    def _cm_annex_pdf(self, line):
        if line["source"] == "attachment":
            return line["control"].message_main_attachment_id.raw
        report = self.env["ir.actions.report"]
        content, _fmt = report._render_qweb_pdf(
            "conformite_maintenance.action_report_control_sheet", line["control"].ids
        )
        return content

    @staticmethod
    def _cm_page_count(content):
        try:
            return len(PdfReader(io.BytesIO(content), strict=False).pages)
        except Exception:  # pylint: disable=broad-except
            return 0

    def _cm_build_fire_file(self):
        """Retourne (contenu, format). Format « pdf » en production."""
        self.ensure_one()
        report = self.env["ir.actions.report"]
        report_ref = "conformite_maintenance.action_report_fire_file"
        front, fmt = report._render_qweb_pdf(report_ref, self.ids, data={"pages": {}})
        if fmt != "pdf":
            return front, fmt
        lines, _na = self._cm_fire_file_lines()
        annexes, pages = [], {}
        page = self._cm_page_count(front) + 1
        for line in lines:
            if not line["source"]:
                continue
            try:
                content = self._cm_annex_pdf(line)
            except Exception:  # pylint: disable=broad-except
                _logger.exception("Annexe illisible pour %s", line["element"].display_name)
                continue
            count = self._cm_page_count(content)
            if not count:
                continue
            pages[str(line["element"].id)] = page
            annexes.append(content)
            page += count
        front, fmt = report._render_qweb_pdf(report_ref, self.ids, data={"pages": pages})
        return merge_pdf([front] + annexes), fmt

    def action_download_fire_file(self):
        self.ensure_one()
        content, fmt = self._cm_build_fire_file()
        if fmt != "pdf":
            raise UserError(_("Le dossier pompier n'a pas pu être généré en PDF."))
        today = fields.Date.context_today(self)
        attachment = self.env["ir.attachment"].create(
            {
                "name": f"Dossier pompier - {self.name} - {today.strftime('%Y-%m-%d')}.pdf",
                "raw": content,
                "mimetype": "application/pdf",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        self.message_post(
            body=_("Dossier pompier généré."), attachment_ids=attachment.ids
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }
