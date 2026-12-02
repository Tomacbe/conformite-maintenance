# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Données des écrans OWL qui reprennent la maquette (fiche bâtiment, patrimoine,
remarques, configuration)."""
from datetime import date, timedelta

from odoo import _, api, fields, models

from .cm_building import STATE_SELECTION, STATE_SEVERITY

STATE_LABELS = dict(STATE_SELECTION)
RESULT_LABELS = {"ok": "Conforme", "remarks": "Conforme avec remarques", "ko": "Non conforme"}


def fmt(date):
    return date.strftime("%d/%m/%Y") if date else ""


class CmElementPage(models.Model):
    _inherit = "cm.element"

    @staticmethod
    def _cm_proof(control, attachment):
        """Preuve de la dernière intervention : pièce jointe Odoo, sinon document Paperless."""
        if attachment:
            return {
                "id": attachment.id,
                "name": attachment.name,
                "mimetype": attachment.mimetype,
                "checksum": attachment.checksum,
            }
        if control and control.paperless_document_id:
            return {
                "paperless_id": control.paperless_document_id,
                "name": _("Paperless n° %s", control.paperless_document_id),
            }
        return False

    def _cm_row(self):
        """Une ligne du tableau de la fiche bâtiment."""
        self.ensure_one()
        control = self.last_control_id
        next_control = self.next_control_id
        attachment = control.message_main_attachment_id if control else False
        type_ = self.control_type_id
        return {
            "id": self.id,
            "name": self.name or type_.name,
            "type": type_.name,
            "code": type_.code,
            "periodicity": type_.periodicity_label,
            "target": self.equipment_id.name or _("Bâtiment"),
            "quantity": self.quantity if self.equipment_id and self.quantity > 1 else 0,
            "provider": (control.provider_id.name or control.user_id.name) if control else "",
            "performed_by": dict(type_._fields["performed_by"].selection).get(type_.performed_by, ""),
            "date": fmt(control.date) if control else "",
            "result": RESULT_LABELS.get(control.result, "") if control else "",
            "result_warn": bool(control and control.result in ("remarks", "ko")),
            "remarks": self.open_remark_count,
            "valid_until": fmt(self.valid_until),
            "state": self.state,
            "label": self.state_label,
            "manual": bool(self.manual_state),
            "manual_note": self.manual_note or "",
            "next": _("Prévu le %s", fmt(next_control.date)) if next_control else "",
            "proof": self._cm_proof(control, attachment),
            "in_fire_file": self.in_fire_file,
        }


class CmBuildingPage(models.Model):
    _inherit = "cm.building"

    @api.model
    def cm_save_matrix_prefs(self, prefs):
        """Vue personnalisée du tableau de conformité (par utilisateur)."""
        allowed = {"hidden_types", "section", "filter", "compact"}
        clean = {key: value for key, value in (prefs or {}).items() if key in allowed}
        self.env.user.sudo().cm_matrix_prefs = clean
        return True

    def _cm_sheet_paperless(self):
        """Documents Paperless du bâtiment (onglet de la fiche), pour les agents."""
        self.ensure_one()
        Document = self.env["cm.paperless.document"]
        if not Document.has_access("read"):
            return False
        states = dict(Document._fields["state"].selection)
        documents = Document.search(
            [("building_id", "=", self.id), ("state", "!=", "ignored")],
            order="date_value desc, created_date desc, id desc",
        )
        return [
            {
                "id": document.id,
                "paperless_id": document.paperless_id,
                "title": document.title or _("Document n° %s", document.paperless_id),
                "type": document.document_type_id.name or "",
                "date": fmt(document.date_value or document.created_date),
                "state": document.state,
                "state_label": states.get(document.state, ""),
                "element": document.element_id.display_name or "",
                "element_state": document.element_id.state or "",
                "element_label": document.element_id.state_label or "",
                "control": (document.control_id or document.existing_control_id).name or "",
                "existing": bool(document.existing_control_id and not document.control_id),
            }
            for document in documents
        ]

    @api.model
    def cm_get_sheet(self, building_id):
        building = self.browse(building_id).exists()
        if not building:
            return False
        today = fields.Date.context_today(self)
        elements = building.element_ids.sorted(
            lambda e: (e.control_type_id.target != "building", e.sequence, e.equipment_id.name or "")
        )
        soon = elements.filtered(lambda e: e.state == "soon").sorted("valid_until")[:1]
        remarks = building.remark_ids.filtered(lambda r: r.state != "lifted").sorted(
            lambda r: (r.deadline or date.max, -int(r.priority))
        )
        planned = building.control_ids.filtered(lambda c: c.state in ("planned", "proposed")).sorted("date")
        paperless = building._cm_sheet_paperless()
        return {
            "id": building.id,
            "name": building.name,
            "has_image": bool(building.image_128),
            "image_unique": str(building.write_date or ""),
            "address": building.address,
            "usage": building.usage or "",
            "manager": building.manager_id.name or "",
            "profile": building.profile_id.name or "",
            "equipment_count": building.equipment_count,
            "can_delete": self.env.user.has_group("conformite_maintenance.group_cm_manager"),
            "rate": building.conformity_rate,
            "soon_note": (
                _("1 contrôle expire dans %s jours", (soon.valid_until - today).days) if soon else ""
            ),
            "paperless": paperless,
            "counts": {
                "elements": len(elements),
                "equipments": building.equipment_count,
                "remarks": len(remarks),
                "paperless": len(paperless or []),
                "controls": building.control_count,
            },
            "rows": [element._cm_row() for element in elements.filtered(lambda e: e.state != "na")],
            "not_applicable": [
                {"id": e.id, "type": e.control_type_id.name, "reason": e.na_reason or ""}
                for e in elements.filtered(lambda e: e.state == "na")
            ],
            "remarks": [
                {
                    "id": remark.id,
                    "name": remark.name,
                    "type": remark.control_type_id.name,
                    "source": (
                        _("Intervention %s du %s", remark.control_id.name, fmt(remark.control_id.date))
                        if remark.control_id
                        else ""
                    ),
                    "deadline": fmt(remark.deadline),
                    "late": remark.is_late,
                    "major": remark.priority == "1",
                    "handled": (
                        remark.provider_id.name
                        if remark.handled_by == "provider" and remark.provider_id
                        else dict(remark._fields["handled_by"].selection).get(remark.handled_by, "")
                    ),
                    "cost": remark.estimated_cost,
                }
                for remark in remarks
            ],
            "planned": [
                {
                    "id": control.id,
                    "type": control.control_type_id.name,
                    "target": control.equipment_id.name or _("Bâtiment"),
                    "date": fmt(control.date),
                    "proposed": control.state == "proposed",
                }
                for control in planned[:6]
            ],
            "equipments": [
                {
                    "id": equipment.id,
                    "name": equipment.name,
                    "icon": equipment.cm_icon,
                    "state": equipment.cm_state,
                    "location": equipment.cm_location or "",
                    "category": equipment.category_id.name or "",
                    "quantity": equipment.cm_quantity,
                    "reference": equipment.serial_no or "",
                    "contract": equipment.cm_contract_id.partner_id.name or equipment.cm_contract_id.name or "",
                    "contract_end": fmt(equipment.cm_contract_end),
                    "documents": equipment.cm_document_count,
                    "controls": [
                        {
                            "id": element.id,
                            "type": element.control_type_id.name,
                            "state": element.state,
                            "label": element.state_label,
                            "valid_until": fmt(element.valid_until),
                        }
                        for element in equipment.cm_element_ids
                    ],
                }
                for equipment in building.equipment_ids
            ],
            "states": [
                {"key": key, "label": label} for key, label in STATE_SELECTION
            ],
        }

    @api.model
    def cm_get_patrimoine(self):
        buildings = self.search([])
        equipments = self.env["maintenance.equipment"].search(
            [("building_id", "in", buildings.ids)], order="category_id, building_id, name"
        )
        groups = {}
        for equipment in equipments:
            key = equipment.category_id.id or 0
            group = groups.setdefault(
                key,
                {
                    "id": key,
                    "title": equipment.category_id.name or _("Sans catégorie"),
                    "types": ", ".join(
                        f"{t.name} ({t.periodicity_label})"
                        for t in equipment.category_id.cm_control_type_ids
                    ),
                    "items": [],
                    "buildings": set(),
                },
            )
            group["buildings"].add(equipment.building_id.id)
            elements = equipment.cm_element_ids
            worst = (
                max(elements, key=lambda e: STATE_SEVERITY[e.state]) if elements else False
            )
            group["items"].append(
                {
                    "id": equipment.id,
                    "name": equipment.name,
                    "icon": equipment.cm_icon,
                    "reference": equipment.serial_no or "",
                    "building": equipment.building_id.name,
                    "building_id": equipment.building_id.id,
                    "quantity": equipment.cm_quantity,
                    "elements": ", ".join(elements.mapped("control_type_id.name")),
                    "state": worst.state if worst else "none",
                    "label": worst.state_label if worst else "",
                }
            )
        result = []
        for group in groups.values():
            group["info"] = _("%(count)s équipement(s) · %(buildings)s bâtiment(s)",
                              count=len(group["items"]), buildings=len(group.pop("buildings")))
            result.append(group)
        orphans = equipments.filtered(lambda e: not e.cm_element_ids)
        return {
            "building_count": len(buildings),
            "equipment_count": len(equipments),
            "groups": result,
            "orphan_count": len(orphans),
            "buildings": [
                {
                    "id": building.id,
                    "name": building.name,
                    "address": building.address or building.section or "",
                    "profile": building.profile_id.name or "",
                    "equipments": building.equipment_count,
                    "rate": building.conformity_rate,
                    "state": building.conformity_state or "none",
                }
                for building in buildings
            ],
        }

    @api.model
    def cm_get_due(self, days=60):
        today = fields.Date.context_today(self)
        elements = self.env["cm.element"].search(
            [("state", "in", ("soon", "expired", "ko")), ("valid_until", "<=", today + timedelta(days=days))],
            order="valid_until",
            limit=8,
        )
        return [
            {
                "id": element.id,
                "building_id": element.building_id.id,
                "state": element.state,
                "label": element.state_label,
                "doc": element.control_type_id.name
                + (f" ({element.equipment_id.name})" if element.equipment_id else ""),
                "building": element.building_id.name,
                "info": (
                    _("Prévu le %s", fmt(element.next_control_id.date))
                    if element.next_control_id
                    else _("À planifier")
                ),
            }
            for element in elements
        ]


class CmRemarkPage(models.Model):
    _inherit = "cm.remark"

    @api.model
    def cm_get_board(self, building_id=False, origin=False):
        domain = []
        if building_id:
            domain.append(("building_id", "=", building_id))
        if origin == "visit":
            domain.append(("control_type_id.code", "=", "VISITE"))
        elif origin == "report":
            domain.append(("control_type_id.code", "!=", "VISITE"))
        remarks = self.search(domain, order="deadline, priority desc, id")
        columns = []
        for key, label in self._fields["state"].selection:
            cards = []
            for remark in remarks.filtered(lambda r, key=key: r.state == key):
                if remark.state == "lifted":
                    due = _("Levée le %s", fmt(remark.lifted_date))
                elif remark.deadline:
                    due = (
                        _("En retard depuis le %s", fmt(remark.deadline))
                        if remark.is_late
                        else _("À lever pour le %s", fmt(remark.deadline))
                    )
                else:
                    due = ""
                if remark.handled_by == "provider":
                    who = remark.provider_id.name or _("Prestataire")
                else:
                    who = _("Interne")
                if remark.estimated_cost:
                    who += " · " + _("%s € estimé", f"{remark.estimated_cost:,.0f}".replace(",", " "))
                cards.append(
                    {
                        "id": remark.id,
                        "name": remark.name,
                        "major": remark.priority == "1",
                        "code": remark.control_type_id.code,
                        "building": remark.building_id.name,
                        "building_id": remark.building_id.id,
                        "source": (
                            _("%s du %s", remark.control_type_id.name, fmt(remark.control_id.date))
                            if remark.control_id
                            else remark.control_type_id.name
                        ),
                        "due": due,
                        "late": remark.is_late,
                        "who": who,
                    }
                )
            columns.append({"key": key, "title": label, "cards": cards})
        buildings = self.env["cm.building"].search([])
        return {
            "columns": columns,
            "buildings": [{"id": b.id, "name": b.name} for b in buildings],
        }

    def cm_move(self, state):
        """Glisser-déposer : « Levée » passe par l'assistant de levée."""
        if state == "lifted":
            return self.action_lift()
        if self.state == "lifted":
            self.action_reopen()
        self.write({"state": state})
        return False


class CmControlTypePage(models.Model):
    _inherit = "cm.control.type"

    @api.model
    def cm_get_config(self):
        types = self.search([])
        params = self.env["ir.config_parameter"].sudo()
        return {
            "types": [
                {
                    "id": t.id,
                    "code": t.code,
                    "name": t.name,
                    "target": (
                        _("Bâtiment")
                        if t.target == "building"
                        else ", ".join(t.equipment_category_ids.mapped("name")) or _("Équipement")
                    ),
                    "periodicity": t.periodicity_label,
                    "alert": _("%s j", t.alert_days) if t.alert_days else "–",
                    "checklist": t.checklist_template_id.name or "",
                    "fire_file": t.in_fire_file,
                    "by": dict(t._fields["performed_by"].selection).get(t.performed_by, ""),
                }
                for t in types
            ],
            "checklists": [
                {"id": c.id, "name": c.name, "points": c.point_count}
                for c in self.env["cm.checklist.template"].search([])
            ],
            "profiles": [
                {"id": p.id, "name": p.name, "types": len(p.control_type_ids), "buildings": p.building_count}
                for p in self.env["cm.building.profile"].search([])
            ],
            "paperless": params.get_param("conformite_maintenance.paperless_enabled") not in (
                False, "", "False", "0"
            ),
            "paperless_url": params.get_param("conformite_maintenance.paperless_url") or "",
            "facility": bool(
                self.env["ir.module.module"].sudo().search_count(
                    [("name", "=", "service_travaux"), ("state", "=", "installed")]
                )
            ),
            "is_manager": self.env.user.has_group("conformite_maintenance.group_cm_manager"),
            "is_system": self.env.user.has_group("base.group_system"),
        }
