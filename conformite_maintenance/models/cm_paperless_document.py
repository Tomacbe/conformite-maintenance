# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .cm_paperless import normalize


class CmPaperlessDoctype(models.Model):
    """Type de document Paperless (pour filtrer par cases à cocher)."""

    _name = "cm.paperless.doctype"
    _description = "Type de document Paperless"
    _order = "name"

    name = fields.Char(string="Type de document", required=True)
    document_count = fields.Integer(compute="_compute_document_count", string="Documents")

    _name_unique = models.Constraint("UNIQUE(name)", "Ce type de document existe déjà.")

    def _compute_document_count(self):
        counts = {
            doctype.id: count
            for doctype, count in self.env["cm.paperless.document"]._read_group(
                [("document_type_id", "in", self.ids)], ["document_type_id"], ["__count"]
            )
        }
        for doctype in self:
            doctype.document_count = counts.get(doctype.id, 0)

    @api.model
    def _cm_get(self, name):
        name = (name or "").strip()
        if not name:
            return self.browse()
        return self.search([("name", "=", name)], limit=1) or self.create({"name": name})


class CmPaperlessRemarkLine(models.Model):
    """Remarque notée en lisant le rapport, avant rattachement ; devient une remarque à lever."""

    _name = "cm.paperless.remark.line"
    _description = "Remarque notée sur un document Paperless"
    _order = "sequence, id"

    document_id = fields.Many2one(
        "cm.paperless.document", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Remarque", required=True)
    priority = fields.Selection(
        [("0", "Mineure"), ("1", "Majeure")], string="Gravité", default="0", required=True
    )
    deadline = fields.Date(string="À lever pour")
    remark_id = fields.Many2one("cm.remark", string="Remarque créée", readonly=True)


class CmPaperlessDocument(models.Model):
    """Document vu dans Paperless : rattaché à une intervention ou en attente de rattachement."""

    _name = "cm.paperless.document"
    _description = "Document Paperless"
    _order = "create_date desc, id desc"
    _rec_name = "title"

    paperless_id = fields.Integer(string="N° Paperless", required=True, index=True)
    title = fields.Char(string="Titre")
    created_date = fields.Date(string="Date du document")
    document_type_name = fields.Char(string="Type (Paperless)")
    document_type_id = fields.Many2one(
        "cm.paperless.doctype", string="Type de document", index=True, readonly=True
    )
    correspondent_name = fields.Char(string="Correspondant (Paperless)")
    correspondent_paperless_id = fields.Integer(string="N° correspondant Paperless")
    partner_id = fields.Many2one(
        "res.partner",
        string="Expéditeur (contact Odoo)",
        help="Société qui a envoyé le rapport (ex. l'organisme de contrôle). Reconnu à partir "
        "du correspondant Paperless ; devient le prestataire de l'intervention.",
    )
    building_value = fields.Char(string="Bâtiment (Paperless)")
    element_value = fields.Char(string="Type de contrôle (Paperless « Élément »)")
    equipment_value = fields.Char(string="Équipement (Paperless)")
    date_value = fields.Date(
        string="Date de l'intervention",
        help="Lue dans Paperless (champ « Date de prestation ») ; modifiable avant rattachement.",
    )
    valid_until_value = fields.Date(string="Valide jusqu'au (Paperless)")
    state = fields.Selection(
        [
            ("pending", "À lire"),
            ("to_link", "À rattacher"),
            ("linked", "Rattaché"),
            ("ignored", "Ignoré"),
        ],
        string="État",
        default="pending",
        required=True,
    )
    match_note = fields.Char(string="Rattachement")
    result = fields.Selection(
        [("ok", "Conforme"), ("remarks", "Conforme avec remarques"), ("ko", "Non conforme")],
        string="Résultat du contrôle",
        help="Repris sur l'intervention au rattachement.",
    )
    remark_line_ids = fields.One2many(
        "cm.paperless.remark.line", "document_id", string="Remarques du rapport"
    )
    ignore_manual = fields.Boolean(
        string="Ignoré à la main",
        help="Ignoré par un utilisateur : la synchronisation ne le reclasse plus.",
    )
    building_id = fields.Many2one("cm.building", string="Bâtiment")
    equipment_id = fields.Many2one(
        "maintenance.equipment",
        string="Équipement",
        domain="[('building_id', '=?', building_id), ('building_id', '!=', False)]",
    )
    element_id = fields.Many2one(
        "cm.element",
        string="Contrôle",
        domain="[('building_id', '=?', building_id), ('equipment_id', '=?', equipment_id)]",
    )
    control_id = fields.Many2one("cm.control", string="Intervention", readonly=True)
    # Où en est le contrôle visé : évite d'ouvrir chaque document pour le savoir.
    element_state = fields.Selection(related="element_id.state", string="Statut du contrôle")
    element_state_label = fields.Char(related="element_id.state_label", string="Statut")
    element_last_date = fields.Date(
        related="element_id.last_control_date", string="Dernière intervention"
    )
    element_valid_until = fields.Date(related="element_id.valid_until", string="Valide jusqu'au")
    existing_control_id = fields.Many2one(
        "cm.control",
        string="Intervention existante",
        compute="_compute_existing_control",
        help="Intervention déjà enregistrée pour ce contrôle à la date de l'intervention : "
        "le document y sera ajouté.",
    )
    next_date = fields.Date(
        string="Prochain contrôle (valide jusqu'au)",
        compute="_compute_next_date",
        store=True,
        readonly=False,
        help="Date de l'intervention + périodicité du type de contrôle (ou date lue dans "
        "Paperless). Modifiable : elle est reprise telle quelle sur l'intervention.",
    )
    url = fields.Char(compute="_compute_url", string="Ouvrir dans Paperless")

    _paperless_id_unique = models.Constraint(
        "UNIQUE(paperless_id)", "Ce document Paperless est déjà connu."
    )

    @api.depends("valid_until_value", "date_value", "created_date", "element_id.control_type_id")
    def _compute_next_date(self):
        for document in self:
            date = document.date_value or document.created_date
            control_type = document.element_id.control_type_id
            if document.valid_until_value:
                document.next_date = document.valid_until_value
            elif date and control_type:
                document.next_date = control_type._add_period(date)
            else:
                document.next_date = False

    @api.depends("element_id", "date_value", "created_date", "control_id")
    def _compute_existing_control(self):
        for document in self:
            date = document.date_value or document.created_date
            control = document.control_id
            if not control and document.element_id and date:
                control = self.env["cm.control"].search(
                    [("element_id", "=", document.element_id.id), ("date", "=", date),
                     ("state", "!=", "cancel")],
                    limit=1,
                )
            document.existing_control_id = control

    @api.model_create_multi
    def create(self, vals_list):
        Doctype = self.env["cm.paperless.doctype"]
        for vals in vals_list:
            if vals.get("document_type_name") and not vals.get("document_type_id"):
                vals["document_type_id"] = Doctype._cm_get(vals["document_type_name"]).id
        return super().create(vals_list)

    def write(self, vals):
        if "document_type_name" in vals and "document_type_id" not in vals:
            vals["document_type_id"] = (
                self.env["cm.paperless.doctype"]._cm_get(vals["document_type_name"]).id
            )
        return super().write(vals)

    @api.model
    def _cm_fill_doctypes(self):
        """Mise à jour du module : types de document des fiches déjà importées."""
        Doctype = self.env["cm.paperless.doctype"]
        for document in self.search([("document_type_id", "=", False), ("document_type_name", "!=", False)]):
            document.document_type_id = Doctype._cm_get(document.document_type_name)

    def _compute_url(self):
        base = (self.env["cm.paperless"]._cm_param("url") or "").rstrip("/")
        for document in self:
            document.url = f"{base}/documents/{document.paperless_id}/details" if base else False

    @api.onchange("building_id")
    def _onchange_building_id(self):
        if self.equipment_id.building_id != self.building_id:
            self.equipment_id = False
        if self.element_id.building_id != self.building_id:
            self.element_id = False

    @api.onchange("equipment_id")
    def _onchange_equipment_id(self):
        if self.equipment_id:
            self.building_id = self.equipment_id.building_id
            if self.element_id.equipment_id != self.equipment_id:
                controls = self.equipment_id.cm_element_ids
                self.element_id = controls if len(controls) == 1 else False

    @api.onchange("element_id")
    def _onchange_element_id(self):
        if self.element_id:
            self.building_id = self.element_id.building_id
            self.equipment_id = self.element_id.equipment_id

    # ------------------------------------------------------------------
    @staticmethod
    def _cm_candidates(value):
        """« MC · Maison communale » → ["MC · Maison communale", "MC", "Maison communale"]."""
        value = (value or "").strip()
        parts = [part.strip() for part in value.split("·") if part.strip()]
        return [value] + parts if len(parts) > 1 else ([value] if value else [])

    def _cm_find_building(self):
        Building = self.env["cm.building"]
        for candidate in self._cm_candidates(self.building_value):
            buildings = Building.search(
                ["|", ("code", "=ilike", candidate), ("name", "=ilike", candidate)]
            )
            if len(buildings) == 1:
                return buildings
        return Building

    def _cm_find_type(self):
        Type = self.env["cm.control.type"]
        for candidate in self._cm_candidates(self.element_value):
            types = Type.search(["|", ("code", "=ilike", candidate), ("name", "=ilike", candidate)])
            if len(types) == 1:
                return types
        return Type

    def _cm_find_partner(self):
        """Le contact Odoo qui correspond au correspondant Paperless (n° lié, sinon nom)."""
        Partner = self.env["res.partner"]
        if self.correspondent_paperless_id:
            partner = Partner.search(
                [("cm_paperless_correspondent_id", "=", self.correspondent_paperless_id)], limit=1
            )
            if partner:
                return partner
        name = (self.correspondent_name or "").strip()
        if not name:
            return Partner
        partners = Partner.search([("name", "=ilike", name), ("is_company", "=", True)]) or Partner.search(
            [("name", "=ilike", name)]
        )
        return partners.commercial_partner_id[:1]

    def _cm_find_equipment(self, building):
        Equipment = self.env["maintenance.equipment"]
        domain = [("building_id", "=", building.id)] if building else [("building_id", "!=", False)]
        for candidate in self._cm_candidates(self.equipment_value):
            equipments = Equipment.search(domain + [("name", "=ilike", candidate)])
            if len(equipments) == 1:
                return equipments
        return Equipment

    def _cm_find_element(self, building, equipment, control_type):
        """Le contrôle visé : par type de contrôle et/ou équipement, s'il est unique."""
        if not (control_type or equipment):
            return self.env["cm.element"]
        elements = building.element_ids
        if control_type:
            elements = elements.filtered(lambda e: e.control_type_id == control_type)
        if equipment:
            elements = elements.filtered(lambda e: e.equipment_id == equipment)
        elif len(elements) > 1 and self.equipment_value:
            elements = elements.filtered(
                lambda e: normalize(e.equipment_id.name) == normalize(self.equipment_value)
            )
        return elements if len(elements) == 1 else elements.browse()

    def _cm_try_match(self, followed=True):
        """Classement automatique d'un document lu dans Paperless.

        - aucun bâtiment ni équipement reconnu → « Ignoré » (simple document Paperless) ;
        - bâtiment ou équipement reconnu → « À rattacher » (bâtiment et équipement pré-remplis) ;
        - contrôle trouvé (type de contrôle et/ou équipement) → intervention créée, « Rattaché ».

        ``followed`` : type de document suivi (rapport) ; sinon pas d'intervention automatique.
        """
        for document in self.filtered(lambda d: d.state != "linked" and not d.ignore_manual):
            existing = self.env["cm.control"].search(
                [("paperless_document_id", "=", document.paperless_id)], limit=1
            )
            if existing:
                document.write(
                    {"state": "linked", "control_id": existing.id, "element_id": existing.element_id.id,
                     "building_id": existing.building_id.id, "equipment_id": existing.equipment_id.id}
                )
                continue
            building = document.building_id or document._cm_find_building()
            equipment = document.equipment_id or document._cm_find_equipment(building)
            if equipment and not building:
                building = equipment.building_id
            if not building:
                document.write({
                    "state": "ignored",
                    "match_note": _("Aucun bâtiment ni équipement reconnu : simple document Paperless."),
                })
                continue
            values = {"state": "to_link", "building_id": building.id, "equipment_id": equipment.id}
            if not document.partner_id:
                values["partner_id"] = document._cm_find_partner().id
            control_type = document._cm_find_type()
            element = document.element_id or document._cm_find_element(building, equipment, control_type)
            values["element_id"] = element.id
            if not element:
                values["match_note"] = (
                    _("Bâtiment reconnu : choisissez le contrôle (type de contrôle ou équipement).")
                    if not (control_type or equipment)
                    else _("Plusieurs contrôles possibles ou aucun : choisissez le contrôle.")
                )
            elif not followed:
                values["match_note"] = _(
                    "Type de document « %s » : vérifiez puis rattachez à la main.",
                    document.document_type_name,
                )
            document.write(values)
            if element and followed:
                document._cm_create_control()

    def _cm_find_intervention(self, date):
        """Intervention à compléter plutôt qu'en créer une nouvelle.

        Même contrôle et même date → même intervention (rapport, attestation, facture…).
        Sinon, l'intervention « prévue » du contrôle reçoit le document.
        """
        Control = self.env["cm.control"]
        domain = [("element_id", "=", self.element_id.id), ("state", "!=", "cancel")]
        same_day = Control.search(domain + [("date", "=", date)], limit=1)
        if same_day:
            return same_day, False
        planned = Control.search(domain + [("state", "=", "planned")], order="date", limit=1)
        return planned, bool(planned)

    def _cm_create_control(self):
        """Crée (ou complète) l'intervention « à valider » avec une copie figée du PDF."""
        self.ensure_one()
        if not self.element_id:
            raise UserError(_("Choisissez le contrôle."))
        partner = self.partner_id or self._cm_find_partner()
        date = self.date_value or self.created_date or fields.Date.context_today(self)
        control, from_planned = self._cm_find_intervention(date)
        if control and not from_planned:
            # Même jour : un document de plus pour la même intervention.
            if not control.paperless_document_id:
                control.paperless_document_id = self.paperless_id
            if not control.provider_id and partner:
                control.provider_id = partner
        else:
            values = {
                "element_id": self.element_id.id,
                "state": "proposed",
                "source": "paperless",
                "paperless_document_id": self.paperless_id,
                "date": date,
            }
            if partner:
                values["provider_id"] = partner.id
            if self.next_date:
                values["valid_until"] = self.next_date
            if control:
                control.write(values)
            else:
                control = self.env["cm.control"].create(values)
        return self._cm_attach_to(control)

    def _cm_attach_to(self, control):
        """Ajoute ce document (copie figée du PDF) à une intervention et le marque « Rattaché »."""
        self.ensure_one()
        try:
            content = self.env["cm.paperless"]._cm_download(self.paperless_id)
        except UserError as error:
            content = False
            control.message_post(body=_("Copie du PDF impossible : %s", error))
        if content:
            attachment = self.env["ir.attachment"].create(
                {
                    "name": f"{self.title or self.paperless_id}.pdf",
                    "raw": content,
                    "mimetype": "application/pdf",
                    "res_model": "cm.control",
                    "res_id": control.id,
                }
            )
            control.message_post(
                body=_("Document importé de Paperless (n° %s).", self.paperless_id),
                attachment_ids=attachment.ids,
            )
        if not control.paperless_document_id:
            control.paperless_document_id = self.paperless_id
        partner = self.partner_id or self._cm_find_partner()
        if partner and not control.provider_id:
            control.provider_id = partner
        # Retient le lien correspondant Paperless ↔ contact pour les prochains documents.
        commercial = partner.commercial_partner_id
        if commercial and self.correspondent_paperless_id and not commercial.cm_paperless_correspondent_id:
            commercial.sudo().cm_paperless_correspondent_id = self.correspondent_paperless_id
        self._cm_push_result(control)
        self.write({
            "state": "linked",
            "ignore_manual": False,
            "partner_id": (control.provider_id or partner).id,
            "control_id": control.id,
            "element_id": control.element_id.id,
            "building_id": control.building_id.id,
            "equipment_id": control.equipment_id.id,
            "match_note": False,
        })
        self.env["cm.paperless"]._cm_safe_write_back(control)
        return control

    def _cm_push_result(self, control):
        """Résultat et remarques notés en lisant le rapport → intervention et remarques à lever."""
        self.ensure_one()
        if self.result:
            control.result = self.result
        Remark = self.env["cm.remark"]
        for line in self.remark_line_ids.filtered(lambda l: not l.remark_id):
            line.remark_id = Remark.create(
                {
                    "name": line.name,
                    "priority": line.priority,
                    "deadline": line.deadline,
                    "control_id": control.id,
                    "element_id": control.element_id.id,
                    "description": _("Relevée dans le document Paperless n° %s.", self.paperless_id),
                }
            )
        if self.remark_line_ids and not self.result and control.result in (False, "ok"):
            control.result = "remarks"

    def action_push_remarks(self):
        """Document déjà rattaché : envoie le résultat et les nouvelles remarques à l'intervention."""
        for document in self.filtered("control_id"):
            document._cm_push_result(document.control_id)
        return True

    def action_link(self):
        self.ensure_one()
        if self.state == "linked" and self.control_id:
            control = self.control_id
        else:
            control = self._cm_create_control()
        return {
            "type": "ir.actions.act_window",
            "res_model": "cm.control",
            "res_id": control.id,
            "view_mode": "form",
        }

    def action_ignore(self):
        """Document non avenu : ignoré, et détaché de l'intervention s'il y était rattaché."""
        for document in self.filtered("control_id"):
            control = document.control_id
            control.message_post(
                body=_("Document Paperless n° %s marqué « non avenu ».", document.paperless_id)
            )
            others = control.paperless_doc_ids - document
            if control.paperless_document_id == document.paperless_id:
                control.paperless_document_id = others[:1].paperless_id or 0
            if control.state == "proposed" and not others and control.source == "paperless":
                control.state = "cancel"
        self.write({"state": "ignored", "ignore_manual": True, "control_id": False})
        return True

    def action_link_selected(self):
        """Bouton de la liste : rattache les documents cochés dont le contrôle est choisi."""
        ready = self.filtered(lambda d: d.state != "linked" and d.element_id)
        for document in ready:
            document._cm_create_control()
        skipped = len(self) - len(ready)
        message = _("%(done)s document(s) rattaché(s).", done=len(ready))
        if skipped:
            message += " " + _("%(n)s sans contrôle choisi ou déjà rattaché(s).", n=skipped)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Paperless"),
                "message": message,
                "type": "success" if ready else "warning",
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_to_link(self):
        self.write({"state": "to_link", "ignore_manual": False})
        return True

    def action_refresh(self):
        service = self.env["cm.paperless"]
        for document in self:
            if document.state != "linked":
                document.state = "pending"
                service._cm_import_document(document.paperless_id)
        return True

    def action_sync_now(self):
        """Bouton de la liste : appelé avec les lignes cochées (ou aucune)."""
        self.env["cm.paperless"]._cm_sync()
        return {"type": "ir.actions.client", "tag": "reload"}
