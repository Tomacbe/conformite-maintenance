# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

COVERAGE = [
    ("full", "Couvert par le contrat"),
    ("labour", "Main-d'œuvre couverte, pièces facturées"),
    ("out", "Hors contrat"),
]
EXPENSE_STATES = [
    ("none", "Sans frais"),
    ("committed", "Engagée"),
    ("invoiced", "Facturée"),
]


class MaintenanceRequest(models.Model):
    """Dépannage : demande de maintenance corrective sur un équipement d'un bâtiment.

    Un dépannage n'est pas un contrôle : il est compté et chiffré sur l'équipement, sans
    effet sur la conformité (pas d'intervention, pas de « valide jusqu'au »).
    """

    _name = "maintenance.request"
    _inherit = ["maintenance.request", "mail.thread.main.attachment", "analytic.mixin"]

    cm_building_id = fields.Many2one(
        related="equipment_id.building_id", store=True, index=True, string="Bâtiment"
    )
    cm_is_repair = fields.Boolean(
        string="Dépannage",
        compute="_compute_cm_is_repair",
        store=True,
        index=True,
        help="Demande corrective sur un équipement du patrimoine.",
    )
    cm_partner_id = fields.Many2one(
        "res.partner", string="Prestataire", tracking=True, index="btree_not_null"
    )
    cm_contract_id = fields.Many2one(
        "cm.contract",
        string="Contrat",
        compute="_compute_cm_contract_id",
        store=True,
        readonly=False,
        index="btree_not_null",
        domain="[('equipment_ids', 'in', equipment_id)]",
    )
    cm_coverage = fields.Selection(
        COVERAGE, string="Prise en charge", default="out", tracking=True
    )
    cm_line_ids = fields.One2many("cm.repair.line", "request_id", string="Pièces et coûts", copy=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    cm_amount = fields.Monetary(
        string="Coût HTVA", compute="_compute_cm_amount", store=True, tracking=True
    )
    cm_expense_state = fields.Selection(
        EXPENSE_STATES,
        string="Dépense",
        compute="_compute_cm_expense_state",
        store=True,
        readonly=False,
        tracking=True,
    )
    cm_invoice_ref = fields.Char(string="N° de facture", tracking=True)
    cm_source = fields.Selection(
        [("manual", "Saisie"), ("paperless", "Paperless")], default="manual", readonly=True,
        string="Origine",
    )
    paperless_document_id = fields.Integer(string="Document Paperless", copy=False, index=True)
    paperless_url = fields.Char(compute="_compute_cm_paperless_url", string="Lien Paperless")
    paperless_doc_ids = fields.One2many(
        "cm.paperless.document", "repair_id", string="Documents Paperless"
    )
    paperless_pick_id = fields.Many2one(
        "cm.paperless.document",
        string="Document Paperless importé",
        compute="_compute_cm_paperless_pick",
        inverse="_inverse_cm_paperless_pick",
        domain="[('kind', '=', 'repair'), ('state', '!=', 'linked'), ('building_id', '=?', cm_building_id)]",
        help="Choisir un document Paperless « Dépannage » déjà importé, au lieu de déposer un fichier.",
    )
    report_upload = fields.Binary(
        string="Déposer le bon d'intervention",
        compute="_compute_cm_report_upload",
        inverse="_inverse_cm_report_upload",
    )
    report_upload_name = fields.Char(copy=False)
    cm_year = fields.Integer(string="Exercice", compute="_compute_cm_year", store=True, index=True)

    @api.depends("maintenance_type", "equipment_id.building_id")
    def _compute_cm_is_repair(self):
        for request in self:
            request.cm_is_repair = request.maintenance_type == "corrective" and bool(
                request.equipment_id.building_id
            )

    @api.depends("request_date")
    def _compute_cm_year(self):
        for request in self:
            request.cm_year = request.request_date.year if request.request_date else 0

    @api.depends("equipment_id", "request_date")
    def _compute_cm_contract_id(self):
        for request in self:
            if request.cm_contract_id and request.equipment_id in request.cm_contract_id.equipment_ids:
                continue
            contracts = request.equipment_id.cm_contract_ids
            day = request.request_date or fields.Date.context_today(request)
            valid = contracts.filtered(
                lambda c: (not c.date_start or c.date_start <= day)
                and (not c.current_end or c.current_end >= day)
            )
            request.cm_contract_id = (valid or contracts)[:1]

    @api.onchange("cm_contract_id")
    def _onchange_cm_contract_id(self):
        if self.cm_contract_id:
            if not self.cm_partner_id:
                self.cm_partner_id = self.cm_contract_id.partner_id
            if not self.analytic_distribution and self.cm_contract_id.analytic_distribution:
                self.analytic_distribution = self.cm_contract_id.analytic_distribution

    @api.onchange("equipment_id")
    def _onchange_cm_equipment(self):
        if self.equipment_id and not self.analytic_distribution:
            distribution = self.equipment_id.cm_contract_id.analytic_distribution
            if distribution:
                self.analytic_distribution = distribution

    @api.depends("cm_line_ids.subtotal")
    def _compute_cm_amount(self):
        for request in self:
            request.cm_amount = sum(request.cm_line_ids.mapped("subtotal"))

    @api.depends("cm_amount", "cm_invoice_ref")
    def _compute_cm_expense_state(self):
        for request in self:
            if not request.cm_amount:
                request.cm_expense_state = "none"
            elif request.cm_invoice_ref:
                request.cm_expense_state = "invoiced"
            elif request.cm_expense_state in (False, "none"):
                request.cm_expense_state = "committed"

    def _compute_cm_paperless_url(self):
        base = (self.env["cm.paperless"]._cm_param("url") or "").rstrip("/")
        for request in self:
            request.paperless_url = (
                f"{base}/documents/{request.paperless_document_id}/details"
                if base and request.paperless_document_id
                else False
            )

    def _compute_cm_paperless_pick(self):
        self.paperless_pick_id = False

    def _inverse_cm_paperless_pick(self):
        for request in self.filtered("paperless_pick_id"):
            request.paperless_pick_id._cm_attach_to_repair(request)

    def _compute_cm_report_upload(self):
        self.report_upload = False

    def _inverse_cm_report_upload(self):
        for request in self.filtered("report_upload"):
            name = request.report_upload_name or f"{request.name}.pdf"
            attachment = self.env["ir.attachment"].create(
                {"name": name, "datas": request.report_upload,
                 "res_model": request._name, "res_id": request.id}
            )
            request.message_post(body=_("Bon d'intervention déposé : %s", name), attachment_ids=attachment.ids)
            request._message_set_main_attachment_id(attachment, force=True)

    def action_cm_open_contract(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "cm.contract",
            "res_id": self.cm_contract_id.id,
            "view_mode": "form",
        }

    @api.model
    def _cm_default_values(self):
        """Valeurs d'un dépannage créé depuis l'app (aussi pour Paperless)."""
        return {"maintenance_type": "corrective"}


class CmRepairLine(models.Model):
    _name = "cm.repair.line"
    _description = "Pièce ou poste d'un dépannage"
    _order = "sequence, id"

    request_id = fields.Many2one(
        "maintenance.request", string="Dépannage", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    part_id = fields.Many2one(
        "cm.equipment.part",
        string="Pièce référencée",
        domain="[('equipment_id', '=', parent.equipment_id)]",
    )
    name = fields.Char(string="Pièce / poste", required=True)
    reference = fields.Char(string="Référence")
    quantity = fields.Float(string="Qté", default=1.0, digits="Product Unit")
    price_unit = fields.Monetary(string="Prix unit. HTVA")
    currency_id = fields.Many2one(related="request_id.currency_id")
    subtotal = fields.Monetary(string="Total HTVA", compute="_compute_subtotal", store=True)

    @api.depends("quantity", "price_unit")
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.price_unit

    @api.onchange("part_id")
    def _onchange_part_id(self):
        if self.part_id:
            self.name = self.part_id.name
            self.reference = self.part_id.reference


class CmEquipmentPart(models.Model):
    """Référence pour commander une pièce de l'équipement (pas de prévision de remplacement)."""

    _name = "cm.equipment.part"
    _description = "Référence de pièce d'un équipement"
    _order = "equipment_id, sequence, name"

    equipment_id = fields.Many2one(
        "maintenance.equipment", string="Équipement", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Pièce", required=True)
    reference = fields.Char(string="Référence")
    size = fields.Char(string="Taille / format")
    supplier_id = fields.Many2one("res.partner", string="Fournisseur")
    note = fields.Char(string="Remarque")

    @api.depends("name", "reference")
    def _compute_display_name(self):
        for part in self:
            part.display_name = f"{part.name} ({part.reference})" if part.reference else part.name


class CmPhoneLine(models.Model):
    """Ligne téléphonique d'un transmetteur (intrusion, incendie, ascenseur…)."""

    _name = "cm.phone.line"
    _description = "Ligne téléphonique"
    _inherit = ["mail.thread"]
    _order = "building_id, name"

    name = fields.Char(string="N° de ligne", required=True, tracking=True)
    active = fields.Boolean(default=True)
    line_type = fields.Selection(
        [("analog", "Analogique"), ("gsm", "GSM (carte SIM)"), ("ip", "IP")],
        string="Type",
        default="gsm",
        required=True,
        tracking=True,
    )
    operator = fields.Char(string="Opérateur", tracking=True)
    sim_number = fields.Char(string="N° de carte SIM", tracking=True)
    customer_number = fields.Char(string="N° client", tracking=True)
    building_id = fields.Many2one("cm.building", string="Bâtiment", index=True, tracking=True)
    equipment_ids = fields.One2many("maintenance.equipment", "cm_phone_line_id", string="Équipements raccordés")
    equipment_count = fields.Integer(compute="_compute_equipment_count", string="Équipements")
    category_ids = fields.Many2many(
        "maintenance.equipment.category", compute="_compute_equipment_count",
        string="Catégories raccordées",
    )
    note = fields.Text(string="Notes")

    @api.depends("equipment_ids", "equipment_ids.category_id")
    def _compute_equipment_count(self):
        for line in self:
            line.equipment_count = len(line.equipment_ids)
            line.category_ids = line.equipment_ids.category_id

    @api.depends("name", "building_id")
    def _compute_display_name(self):
        for line in self:
            line.display_name = (
                f"{line.name} · {line.building_id.code or line.building_id.name}"
                if line.building_id else line.name
            )

    @api.model
    def _search_display_name(self, operator, value):
        """Recherche par numéro (avec ou sans espaces), par n° de SIM ou par n° client."""
        if operator in ("ilike", "like", "=ilike", "=like") and value:
            compact = str(value).replace(" ", "").replace(".", "").replace("/", "")
            return ["|", "|", "|", ("name", operator, value), ("name", operator, compact),
                    ("sim_number", operator, value), ("customer_number", operator, value)]
        return super()._search_display_name(operator, value)


class MaintenanceEquipmentCategory(models.Model):
    _inherit = "maintenance.equipment.category"

    cm_requires_line = fields.Boolean(
        string="Exige une ligne téléphonique",
        help="Les équipements de cette catégorie (intrusion, incendie, ascenseur…) doivent "
        "avoir une ligne : ceux qui n'en ont pas sont signalés.",
    )


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    cm_contract_ids = fields.Many2many(
        "cm.contract",
        "cm_contract_equipment_rel",
        "equipment_id",
        "contract_id",
        string="Contrats de maintenance",
    )
    cm_repair_ids = fields.One2many(
        "maintenance.request", "equipment_id", string="Dépannages",
        domain=[("cm_is_repair", "=", True)],
    )
    cm_location = fields.Char(string="Emplacement", help="Local, étage… dans le bâtiment.")
    cm_repair_count = fields.Integer(compute="_compute_cm_repairs", string="Nombre de dépannages")
    cm_repair_count_12m = fields.Integer(compute="_compute_cm_repairs", string="Dépannages (12 mois)")
    cm_repair_cost_year = fields.Monetary(
        compute="_compute_cm_repairs", string="Coût des dépannages (année)",
        currency_field="cm_currency_id",
    )
    cm_repair_cost_total = fields.Monetary(
        compute="_compute_cm_repairs", string="Coût des dépannages (total)",
        currency_field="cm_currency_id",
    )
    cm_currency_id = fields.Many2one(related="company_id.currency_id", string="Devise")
    cm_phone_line_id = fields.Many2one(
        "cm.phone.line", string="Ligne téléphonique", index="btree_not_null", tracking=True,
        domain="['|', ('building_id', '=', False), ('building_id', '=', building_id)]",
    )
    cm_phone_line_type = fields.Selection(related="cm_phone_line_id.line_type", string="Type de ligne")
    cm_phone_line_shared_ids = fields.Many2many(
        "maintenance.equipment", compute="_compute_cm_phone_line_shared", string="Ligne aussi utilisée par"
    )
    cm_requires_line = fields.Boolean(related="category_id.cm_requires_line", string="Exige une ligne")
    cm_missing_line = fields.Boolean(
        compute="_compute_cm_missing_line", search="_search_cm_missing_line",
        string="Sans ligne connue",
    )
    cm_memo = fields.Html(
        string="Mémo technique",
        groups="conformite_maintenance.group_cm_infra",
        help="Codes installateur, procédures… visible seulement pour le groupe Infrastructure.",
    )
    cm_part_ids = fields.One2many("cm.equipment.part", "equipment_id", string="Références de pièces")

    def _compute_cm_repairs(self):
        today = fields.Date.context_today(self)
        since = today - relativedelta(months=12)
        data = {}
        for equipment_id, request_date, amount in self.env["maintenance.request"]._read_group(
            [("equipment_id", "in", self.ids), ("cm_is_repair", "=", True)],
            ["equipment_id", "request_date:day"],
            ["cm_amount:sum"],
        ):
            data.setdefault(equipment_id.id, []).append((request_date, amount, 1))
        # _read_group par jour regroupe les dépannages du même jour : on recompte.
        counts = dict(
            (equipment.id, count)
            for equipment, count in self.env["maintenance.request"]._read_group(
                [("equipment_id", "in", self.ids), ("cm_is_repair", "=", True)],
                ["equipment_id"], ["__count"],
            )
        )
        counts_12m = dict(
            (equipment.id, count)
            for equipment, count in self.env["maintenance.request"]._read_group(
                [("equipment_id", "in", self.ids), ("cm_is_repair", "=", True),
                 ("request_date", ">", since)],
                ["equipment_id"], ["__count"],
            )
        )
        for equipment in self:
            rows = data.get(equipment.id, [])
            equipment.cm_repair_count = counts.get(equipment.id, 0)
            equipment.cm_repair_count_12m = counts_12m.get(equipment.id, 0)
            equipment.cm_repair_cost_total = sum(amount for _day, amount, _n in rows)
            equipment.cm_repair_cost_year = sum(
                amount for day, amount, _n in rows if day and day.year == today.year
            )

    @api.depends("cm_phone_line_id.equipment_ids")
    def _compute_cm_phone_line_shared(self):
        for equipment in self:
            equipment.cm_phone_line_shared_ids = equipment.cm_phone_line_id.equipment_ids - equipment

    @api.depends("cm_phone_line_id", "category_id.cm_requires_line")
    def _compute_cm_missing_line(self):
        for equipment in self:
            equipment.cm_missing_line = bool(
                equipment.category_id.cm_requires_line and not equipment.cm_phone_line_id
            )

    def _search_cm_missing_line(self, operator, value):
        if operator != "in":
            return NotImplemented
        domain = [("category_id.cm_requires_line", "=", True), ("cm_phone_line_id", "=", False)]
        if True in value and False in value:
            return []
        return domain if True in value else ["!", "&", *domain]

    def action_cm_open_repairs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("conformite_maintenance.cm_repair_action")
        action["domain"] = [("equipment_id", "=", self.id), ("cm_is_repair", "=", True)]
        action["context"] = {
            "default_equipment_id": self.id,
            "default_maintenance_type": "corrective",
            "default_name": _("Dépannage %s", self.name),
        }
        return action

    def action_cm_new_repair(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Enregistrer un dépannage"),
            "res_model": "maintenance.request",
            "view_mode": "form",
            "views": [(self.env.ref("conformite_maintenance.cm_repair_view_form").id, "form")],
            "context": {
                "default_equipment_id": self.id,
                "default_maintenance_type": "corrective",
            },
        }
