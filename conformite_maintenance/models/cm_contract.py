# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

CONTRACT_STATES = [
    ("future", "À venir"),
    ("running", "En cours"),
    ("notice", "Préavis proche"),
    ("expired", "Échu"),
]


class CmContract(models.Model):
    """Contrat de maintenance : un prestataire, plusieurs équipements, un préavis."""

    _name = "cm.contract"
    _description = "Contrat de maintenance"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin", "analytic.mixin"]
    _order = "date_end, name"

    name = fields.Char(string="Contrat", required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", string="Société", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", string="Prestataire", tracking=True, index=True)
    partner_phone = fields.Char(related="partner_id.phone", string="Téléphone du prestataire")
    reference = fields.Char(string="N° de contrat / marché", tracking=True)
    equipment_ids = fields.Many2many(
        "maintenance.equipment",
        "cm_contract_equipment_rel",
        "contract_id",
        "equipment_id",
        string="Équipements couverts",
        domain="[('building_id', '!=', False)]",
    )
    equipment_count = fields.Integer(compute="_compute_equipment_count", string="Équipements")
    building_ids = fields.Many2many(
        "cm.building", compute="_compute_equipment_count", string="Bâtiments"
    )
    # Premier équipement et bâtiment : utilisés pour le classement dans Paperless.
    equipment_id = fields.Many2one(
        "maintenance.equipment", compute="_compute_equipment_count", string="Équipement principal"
    )
    building_id = fields.Many2one("cm.building", compute="_compute_equipment_count", string="Bâtiment")

    date_start = fields.Date(string="Début", tracking=True)
    date_end = fields.Date(string="Fin", tracking=True)
    renewal = fields.Selection(
        [("none", "Non"), ("tacit", "Tacite")],
        string="Reconduction",
        default="none",
        required=True,
        tracking=True,
    )
    renewal_months = fields.Integer(
        string="Durée de reconduction (mois)",
        default=12,
        help="Durée de chaque période de reconduction tacite.",
    )
    notice_months = fields.Integer(
        string="Préavis (mois)", default=3, tracking=True,
        help="Délai de résiliation avant la fin (ou la fin de la période reconduite).",
    )
    current_end = fields.Date(
        string="Fin de la période en cours",
        compute="_compute_dates",
        store=True,
        help="Fin du contrat, ou de la période reconduite en cours pour une reconduction tacite.",
    )
    notice_date = fields.Date(
        string="Résilier avant le",
        compute="_compute_dates",
        store=True,
        tracking=True,
    )
    alert_days = fields.Integer(
        string="Alerte (jours avant le préavis)", default=90,
        help="Le contrat passe en « préavis proche » ce nombre de jours avant la date de résiliation.",
    )
    state = fields.Selection(
        CONTRACT_STATES, string="État", compute="_compute_state", search="_search_state"
    )
    amount_annual = fields.Monetary(string="Montant annuel HTVA", tracking=True)
    billing = fields.Selection(
        [("monthly", "Mensuelle"), ("quarterly", "Trimestrielle"), ("annual", "Annuelle")],
        string="Facturation",
        default="annual",
    )
    scope = fields.Text(string="Ce qui est couvert")
    note = fields.Html(string="Notes")
    paperless_document_id = fields.Integer(string="Document Paperless", copy=False, index=True)
    paperless_url = fields.Char(compute="_compute_paperless_url", string="Lien Paperless")
    report_upload = fields.Binary(
        string="Déposer le contrat",
        compute="_compute_report_upload",
        inverse="_inverse_report_upload",
    )
    report_upload_name = fields.Char(copy=False)
    repair_ids = fields.One2many("maintenance.request", "cm_contract_id", string="Dépannages")
    repair_count = fields.Integer(compute="_compute_repair_count", string="Nombre de dépannages")
    legacy_document_ids = fields.One2many(
        "cm.equipment.document", "cm_contract_id", string="Ancienne fiche (avant 19.0.0.1.0)"
    )

    @api.depends("equipment_ids", "equipment_ids.building_id")
    def _compute_equipment_count(self):
        for contract in self:
            contract.equipment_count = len(contract.equipment_ids)
            contract.building_ids = contract.equipment_ids.building_id
            contract.equipment_id = contract.equipment_ids[:1]
            contract.building_id = contract.equipment_ids[:1].building_id

    def _compute_repair_count(self):
        counts = {
            contract.id: count
            for contract, count in self.env["maintenance.request"]._read_group(
                [("cm_contract_id", "in", self.ids)], ["cm_contract_id"], ["__count"]
            )
        }
        for contract in self:
            contract.repair_count = counts.get(contract.id, 0)

    @api.model
    def _cm_today(self):
        return fields.Date.context_today(self)

    @api.depends("date_end", "renewal", "renewal_months", "notice_months")
    def _compute_dates(self):
        today = self._cm_today()
        for contract in self:
            end = contract.date_end
            if end and contract.renewal == "tacit" and contract.renewal_months > 0:
                # Période reconduite en cours : la première fin encore à venir.
                guard = 0
                while end < today and guard < 600:
                    end += relativedelta(months=contract.renewal_months)
                    guard += 1
            contract.current_end = end
            contract.notice_date = (
                end - relativedelta(months=contract.notice_months)
                if end and contract.notice_months
                else end
            )

    @api.model
    def _cm_refresh_dates(self):
        """Cron quotidien : la période reconduite avance avec le temps."""
        self.search([("renewal", "=", "tacit"), ("date_end", "!=", False)])._compute_dates()

    def _cm_state_on(self, today):
        self.ensure_one()
        if self.date_start and self.date_start > today:
            return "future"
        if self.current_end and self.current_end < today:
            return "expired"
        if self.notice_date and self.notice_date - relativedelta(days=self.alert_days) <= today:
            return "notice" if self.notice_date >= today or self.renewal == "none" else "running"
        return "running"

    @api.depends("date_start", "current_end", "notice_date", "alert_days", "renewal")
    def _compute_state(self):
        today = self._cm_today()
        for contract in self:
            contract.state = contract._cm_state_on(today)

    def _search_state(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        today = self._cm_today()
        ids = [c.id for c in self.with_context(active_test=False).search([]) if c._cm_state_on(today) in value]
        return [("id", operator, ids)]

    def _compute_paperless_url(self):
        base = (self.env["cm.paperless"]._cm_param("url") or "").rstrip("/")
        for contract in self:
            contract.paperless_url = (
                f"{base}/documents/{contract.paperless_document_id}/details"
                if base and contract.paperless_document_id
                else False
            )

    def _compute_report_upload(self):
        self.report_upload = False

    def _inverse_report_upload(self):
        for contract in self.filtered("report_upload"):
            name = contract.report_upload_name or f"{contract.name}.pdf"
            attachment = self.env["ir.attachment"].create(
                {"name": name, "datas": contract.report_upload,
                 "res_model": contract._name, "res_id": contract.id}
            )
            contract.message_post(body=_("Document déposé : %s", name), attachment_ids=attachment.ids)
            contract._message_set_main_attachment_id(attachment, force=True)

    # ------------------------------------------------------------------
    # Budget
    # ------------------------------------------------------------------
    def _cm_amount_for_year(self, year):
        """Montant du contrat imputé à l'exercice : au prorata des mois couverts."""
        self.ensure_one()
        if not self.amount_annual:
            return 0.0
        year_start, year_end = date(year, 1, 1), date(year, 12, 31)
        start = max(self.date_start or year_start, year_start)
        end = year_end
        if self.renewal == "none" and self.date_end:
            end = min(self.date_end, year_end)
        if end < start:
            return 0.0
        months = (end.year - start.year) * 12 + end.month - start.month + 1
        return self.amount_annual * min(months, 12) / 12.0

    # ------------------------------------------------------------------
    def action_open_repairs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("conformite_maintenance.cm_repair_action")
        action["domain"] = [("cm_contract_id", "=", self.id)]
        action["context"] = {"default_cm_contract_id": self.id, "default_cm_partner_id": self.partner_id.id}
        return action

    def action_open_file(self):
        self.ensure_one()
        attachment = self.message_main_attachment_id
        if not attachment:
            return False
        return {"type": "ir.actions.act_url", "url": f"/web/content/{attachment.id}", "target": "new"}

    # ------------------------------------------------------------------
    # Reprise des anciens contrats (documents d'équipement de type « Contrat »)
    # ------------------------------------------------------------------
    @api.model
    def _cm_migrate_legacy_contracts(self):
        """Chaque ancien « contrat » d'équipement devient un contrat de maintenance.

        Les fiches identiques (même intitulé, prestataire, référence et dates) sur plusieurs
        équipements forment un seul contrat qui les couvre tous. Le fichier est repris comme
        pièce jointe principale ; l'ancienne fiche est supprimée.
        """
        Document = self.env["cm.equipment.document"].sudo().with_context(active_test=False)
        legacy = Document.search([("doc_type", "=", "contract"), ("cm_contract_id", "=", False)])
        groups = {}
        for document in legacy:
            key = (
                (document.name or "").strip().lower(),
                document.partner_id.id,
                (document.reference or "").strip().lower(),
                document.date_start,
                document.date_end,
            )
            groups.setdefault(key, Document)
            groups[key] |= document
        Paperless = self.env["cm.paperless.document"].sudo()
        contracts = self.browse()
        for documents in groups.values():
            first = documents[0]
            contract = self.sudo().create({
                "name": first.name,
                "partner_id": first.partner_id.id,
                "reference": first.reference,
                "date_start": first.date_start,
                "date_end": first.date_end,
                "equipment_ids": [(6, 0, documents.equipment_id.ids)],
                "note": first.note and f"<p>{first.note}</p>" or False,
                "paperless_document_id": first.paperless_document_id,
            })
            for document in documents.filtered("file"):
                attachment = self.env["ir.attachment"].sudo().create({
                    "name": document.file_name or f"{document.name}.pdf",
                    "datas": document.file,
                    "res_model": contract._name,
                    "res_id": contract.id,
                })
                if not contract.message_main_attachment_id:
                    contract._message_set_main_attachment_id(attachment, force=True)
            Paperless.search([("equipment_document_id", "in", documents.ids)]).write(
                {"contract_id": contract.id, "equipment_document_id": False}
            )
            contract.message_post(body=_("Repris des contrats et documents d'équipement."))
            documents.cm_contract_id = contract
            documents.unlink()
            contracts |= contract
        return contracts
