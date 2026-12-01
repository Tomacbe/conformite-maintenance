# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models

DOC_TYPES = [
    # « Contrat » : fiches d'avant 19.0.0.1.0, reprises en contrats de maintenance (cm.contract).
    ("contract", "Contrat (ancien)"),
    ("datasheet", "Fiche technique"),
    ("manual", "Mode d'emploi"),
    ("certificate", "Certificat / attestation"),
    ("other", "Autre"),
]


class CmEquipmentDocument(models.Model):
    """Contrat ou document technique d'un équipement, avec sa pièce jointe."""

    _name = "cm.equipment.document"
    _description = "Contrat ou document d'équipement"
    _order = "doc_type, date_end desc, name"

    equipment_id = fields.Many2one(
        "maintenance.equipment", string="Équipement", required=True, index=True, ondelete="cascade"
    )
    building_id = fields.Many2one(related="equipment_id.building_id", store=True, string="Bâtiment")
    doc_type = fields.Selection(DOC_TYPES, string="Type", required=True, default="manual")
    cm_contract_id = fields.Many2one(
        "cm.contract", string="Repris dans le contrat", readonly=True, index="btree_not_null"
    )
    name = fields.Char(string="Intitulé", required=True)
    partner_id = fields.Many2one(
        "res.partner", string="Société",
        help="Prestataire du contrat, fabricant ou fournisseur du document.",
    )
    reference = fields.Char(string="Référence", help="N° de contrat, de marché, modèle…")
    date_start = fields.Date(string="Début")
    date_end = fields.Date(string="Fin")
    file = fields.Binary(string="Pièce jointe", attachment=True)
    file_name = fields.Char(string="Nom du fichier")
    file_mimetype = fields.Char(compute="_compute_file_mimetype")
    file_is_pdf = fields.Boolean(compute="_compute_file_mimetype")
    file_is_image = fields.Boolean(compute="_compute_file_mimetype")
    note = fields.Text(string="Notes")
    paperless_document_id = fields.Integer(string="Document Paperless", copy=False, index=True)
    paperless_url = fields.Char(compute="_compute_paperless_url", string="Lien Paperless")
    is_active = fields.Boolean(
        string="En cours", compute="_compute_is_active", search="_search_is_active",
        help="Contrat sans date de fin, ou dont la fin n'est pas dépassée.",
    )

    @api.depends("file")
    def _compute_file_mimetype(self):
        Attachment = self.env["ir.attachment"].sudo()
        for document in self:
            attachment = Attachment.search(
                [("res_model", "=", self._name), ("res_id", "=", document.id), ("res_field", "=", "file")],
                limit=1,
            ) if document.id and document.file else Attachment
            document.file_mimetype = attachment.mimetype or ""
            document.file_is_pdf = document.file_mimetype == "application/pdf"
            document.file_is_image = document.file_mimetype.startswith("image/")

    def _compute_paperless_url(self):
        base = (self.env["cm.paperless"]._cm_param("url") or "").rstrip("/")
        for document in self:
            document.paperless_url = (
                f"{base}/documents/{document.paperless_document_id}/details"
                if base and document.paperless_document_id else False
            )

    def _compute_is_active(self):
        today = fields.Date.context_today(self)
        for document in self:
            document.is_active = document.doc_type == "contract" and (
                not document.date_end or document.date_end >= today
            ) and (not document.date_start or document.date_start <= today)

    def _search_is_active(self, operator, value):
        if operator != "in":
            return NotImplemented
        today = fields.Date.context_today(self)
        domain = [
            ("doc_type", "=", "contract"),
            "|", ("date_end", "=", False), ("date_end", ">=", today),
            "|", ("date_start", "=", False), ("date_start", "<=", today),
        ]
        if True in value and False in value:
            return []
        return domain if True in value else ["!", *domain]

    def action_open_file(self):
        """Ouvre la pièce jointe dans un nouvel onglet (PDF affiché par le navigateur)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/file/{self.file_name or 'document'}",
            "target": "new",
        }


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    cm_document_ids = fields.One2many(
        "cm.equipment.document", "equipment_id", string="Contrats et documents"
    )
    cm_document_count = fields.Integer(compute="_compute_cm_contract", string="Documents")
    cm_contract_id = fields.Many2one(
        "cm.contract", compute="_compute_cm_contract", string="Contrat en cours"
    )
    cm_contract_partner_id = fields.Many2one(
        "res.partner", compute="_compute_cm_contract", string="Prestataire du contrat"
    )
    cm_contract_phone = fields.Char(compute="_compute_cm_contract", string="Téléphone")
    cm_contract_end = fields.Date(compute="_compute_cm_contract", string="Contrat jusqu'au")
    cm_contract_notice_date = fields.Date(compute="_compute_cm_contract", string="Résilier avant le")

    @api.depends(
        "cm_document_ids", "cm_contract_ids.date_start", "cm_contract_ids.current_end",
        "cm_contract_ids.active", "cm_contract_ids.partner_id", "cm_contract_ids.notice_date",
    )
    def _compute_cm_contract(self):
        today = fields.Date.context_today(self)
        for equipment in self:
            contracts = equipment.cm_contract_ids.filtered(
                lambda c: (not c.date_start or c.date_start <= today)
                and (not c.current_end or c.current_end >= today)
            ).sorted(lambda c: c.current_end or fields.Date.to_date("9999-12-31"), reverse=True)
            equipment.cm_document_count = len(equipment.cm_document_ids)
            equipment.cm_contract_id = contracts[:1]
            equipment.cm_contract_end = contracts[:1].current_end
            equipment.cm_contract_partner_id = contracts[:1].partner_id
            equipment.cm_contract_phone = contracts[:1].partner_id.phone
            equipment.cm_contract_notice_date = contracts[:1].notice_date
