# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""État de conformité du parc de bâtiments : historique et rapport au collège communal."""
from datetime import date as date_cls, datetime, time, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .cm_building import STATE_SELECTION, STATE_SEVERITY

COUNTED_STATES = ("valid", "soon", "expired", "ko", "missing", "na")


def quarter_start(day):
    return date_cls(day.year, 3 * ((day.month - 1) // 3) + 1, 1)


def quarter_label(day):
    return f"T{(day.month - 1) // 3 + 1} {day.year}"


def last_quarter(today):
    """(début, fin) du dernier trimestre terminé."""
    end = quarter_start(today) - timedelta(days=1)
    return quarter_start(end), end


class CmComplianceSnapshot(models.Model):
    """État du parc à une date : chiffres par bâtiment, gardés pour comparer dans le temps."""

    _name = "cm.compliance.snapshot"
    _description = "État du parc à une date (historique)"
    _order = "date desc, id desc"

    name = fields.Char(compute="_compute_name", store=True, string="État du parc")
    date = fields.Date(string="Situation au", required=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    origin = fields.Selection(
        [
            ("quarter", "Clôture du trimestre (automatique)"),
            ("report", "Rapport au collège"),
            ("manual", "À la main"),
        ],
        string="Origine",
        required=True,
        default="manual",
    )
    method = fields.Selection(
        [
            ("live", "État enregistré ce jour-là"),
            ("rebuilt", "Reconstitué à partir des interventions"),
        ],
        string="Calcul",
        required=True,
        default="live",
        help="« Reconstitué » : situation passée recalculée à partir des interventions "
        "réalisées et de leur validité. Les statuts forcés et « non applicable » sont repris "
        "tels qu'ils étaient au moment du calcul.",
    )
    line_ids = fields.One2many("cm.compliance.snapshot.line", "snapshot_id", string="Détail par bâtiment")
    building_count = fields.Integer(compute="_compute_totals", store=True, string="Bâtiments")
    applicable_count = fields.Integer(compute="_compute_totals", store=True, string="Contrôles exigés")
    ok_count = fields.Integer(compute="_compute_totals", store=True, string="En ordre")
    valid_count = fields.Integer(compute="_compute_totals", store=True, string="Valides")
    soon_count = fields.Integer(compute="_compute_totals", store=True, string="Expirent bientôt")
    expired_count = fields.Integer(compute="_compute_totals", store=True, string="Expirés")
    ko_count = fields.Integer(compute="_compute_totals", store=True, string="Non conformes")
    missing_count = fields.Integer(compute="_compute_totals", store=True, string="Manquants")
    open_remark_count = fields.Integer(compute="_compute_totals", store=True, string="Remarques ouvertes")
    late_remark_count = fields.Integer(compute="_compute_totals", store=True, string="Remarques en retard")
    rate = fields.Float(compute="_compute_totals", store=True, string="Conformité (%)", digits=(5, 1))

    @api.depends("date")
    def _compute_name(self):
        for snapshot in self:
            snapshot.name = (
                _("État du parc au %s", snapshot.date.strftime("%d/%m/%Y")) if snapshot.date else False
            )

    @api.depends(
        "line_ids.applicable_count", "line_ids.valid_count", "line_ids.soon_count",
        "line_ids.expired_count", "line_ids.ko_count", "line_ids.missing_count",
        "line_ids.open_remark_count", "line_ids.late_remark_count",
    )
    def _compute_totals(self):
        for snapshot in self:
            lines = snapshot.line_ids
            snapshot.building_count = len(lines)
            for key in ("applicable", "valid", "soon", "expired", "ko", "missing",
                        "open_remark", "late_remark"):
                snapshot[f"{key}_count"] = sum(lines.mapped(f"{key}_count"))
            snapshot.ok_count = snapshot.valid_count + snapshot.soon_count
            snapshot.rate = (
                round(100.0 * snapshot.ok_count / snapshot.applicable_count, 1)
                if snapshot.applicable_count else 0.0
            )

    # ------------------------------------------------------------------
    @api.model
    def _cm_remarks_at(self, building_ids, day):
        """Remarques ouvertes à la fin de ``day`` (créées avant, pas encore levées)."""
        end = datetime.combine(day, time.max)
        remarks = self.env["cm.remark"].search(
            [("building_id", "in", building_ids), ("create_date", "<=", end)]
        )
        return remarks.filtered(
            lambda r: r.state != "lifted" or (r.lifted_date and r.lifted_date > day)
        )

    @api.model
    def _cm_building_figures(self, day, live):
        """Chiffres par bâtiment à la date ``day`` (état enregistré ou reconstitué)."""
        buildings = self.env["cm.building"].search(
            [("company_id", "=", self.env.company.id)]
        )
        remarks = self._cm_remarks_at(buildings.ids, day)
        result = []
        for building in buildings:
            counts = dict.fromkeys(COUNTED_STATES, 0)
            for element in building.element_ids.filtered("active"):
                state = element.state if live else element._cm_state_at(day)[0]
                if state:
                    counts[state] += 1
            applicable = sum(counts.values()) - counts["na"]
            if not applicable and not counts["na"]:
                continue
            open_remarks = remarks.filtered(lambda r, b=building: r.building_id == b)
            result.append({
                "building_id": building.id,
                "applicable_count": applicable,
                "valid_count": counts["valid"],
                "soon_count": counts["soon"],
                "expired_count": counts["expired"],
                "ko_count": counts["ko"],
                "missing_count": counts["missing"],
                "na_count": counts["na"],
                "open_remark_count": len(open_remarks),
                "late_remark_count": len(
                    open_remarks.filtered(lambda r: r.deadline and r.deadline < day)
                ),
            })
        return result

    @api.model
    def _cm_take(self, day, origin="manual"):
        """Enregistre l'état du parc au ``day``. Aujourd'hui : état enregistré ; avant : reconstitué."""
        live = day >= fields.Date.context_today(self)
        return self.create({
            "date": day,
            "origin": origin,
            "method": "live" if live else "rebuilt",
            "line_ids": [(0, 0, values) for values in self._cm_building_figures(day, live)],
        })

    @api.model
    def _cm_get(self, day, origin="report"):
        """État au ``day`` : celui déjà enregistré (clôture d'abord), sinon calculé et gardé."""
        if day >= fields.Date.context_today(self):
            return self._cm_take(day, origin)  # aujourd'hui : toujours l'état du moment
        existing = self.search(
            [("date", "=", day), ("company_id", "=", self.env.company.id)],
            order="method, id desc",  # « live » (clôture) avant « rebuilt »
            limit=1,
        )
        return existing or self._cm_take(day, origin)

    @api.model
    def _cron_quarter_close(self):
        """Premier jour du trimestre : garde l'état du parc à la fin du trimestre écoulé.

        Les états enregistrés la veille (recalculés chaque nuit) sont ceux de la fin du trimestre.
        """
        today = fields.Date.context_today(self)
        day = today - timedelta(days=1)
        for company in self.env["res.company"].search([]):
            model = self.with_company(company).with_context(allowed_company_ids=[company.id])
            if model.search_count([("date", "=", day), ("company_id", "=", company.id),
                                   ("method", "=", "live")]):
                continue
            model.create({
                "date": day,
                "origin": "quarter",
                "method": "live",
                "company_id": company.id,
                "line_ids": [(0, 0, values) for values in model._cm_building_figures(day, True)],
            })

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "cm.compliance.snapshot.line",
            "view_mode": "list",
            "domain": [("snapshot_id", "=", self.id)],
        }


class CmComplianceSnapshotLine(models.Model):
    _name = "cm.compliance.snapshot.line"
    _description = "État d'un bâtiment à une date"
    _order = "rate, building_id"

    snapshot_id = fields.Many2one(
        "cm.compliance.snapshot", required=True, ondelete="cascade", index=True
    )
    date = fields.Date(related="snapshot_id.date", store=True, string="Situation au")
    building_id = fields.Many2one("cm.building", string="Bâtiment", required=True, ondelete="cascade")
    applicable_count = fields.Integer(string="Contrôles exigés")
    valid_count = fields.Integer(string="Valides")
    soon_count = fields.Integer(string="Expirent bientôt")
    expired_count = fields.Integer(string="Expirés")
    ko_count = fields.Integer(string="Non conformes")
    missing_count = fields.Integer(string="Manquants")
    na_count = fields.Integer(string="Non applicables")
    open_remark_count = fields.Integer(string="Remarques ouvertes")
    late_remark_count = fields.Integer(string="Remarques en retard")
    rate = fields.Float(compute="_compute_rate", store=True, string="Conformité (%)", digits=(5, 1))
    worst_state = fields.Selection(STATE_SELECTION, compute="_compute_rate", store=True, string="État")

    @api.depends("applicable_count", "valid_count", "soon_count", "expired_count", "ko_count",
                 "missing_count", "na_count")
    def _compute_rate(self):
        for line in self:
            ok = line.valid_count + line.soon_count
            line.rate = round(100.0 * ok / line.applicable_count, 1) if line.applicable_count else 0.0
            present = [state for state in COUNTED_STATES if line[f"{state}_count"]]
            line.worst_state = (
                max(present, key=lambda state: STATE_SEVERITY[state]) if present else False
            )


class CmCollegeReport(models.Model):
    """Rapport trimestriel au collège communal : état du parc, sans pièces justificatives."""

    _name = "cm.college.report"
    _description = "Rapport de conformité au collège communal"
    _inherit = ["mail.thread"]
    _order = "date_to desc, id desc"

    name = fields.Char(string="Rapport", compute="_compute_name", store=True, readonly=False)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    period = fields.Selection(
        [
            ("last", "Trimestre écoulé"),
            ("current", "Trimestre en cours (jusqu'à aujourd'hui)"),
            ("custom", "Autre période"),
        ],
        string="Période",
        default="last",
        required=True,
    )
    date_from = fields.Date(
        string="Du", compute="_compute_dates", store=True, readonly=False, required=True
    )
    date_to = fields.Date(
        string="Au", compute="_compute_dates", store=True, readonly=False, required=True
    )
    intro = fields.Html(
        string="Message au collège",
        help="Texte libre en tête du rapport : contexte, décisions ou budgets demandés.",
    )
    state = fields.Selection(
        [("draft", "Brouillon"), ("done", "Généré")], default="draft", required=True,
        string="État", tracking=True,
    )
    snapshot_start_id = fields.Many2one(
        "cm.compliance.snapshot", string="Situation de départ", readonly=True
    )
    snapshot_end_id = fields.Many2one(
        "cm.compliance.snapshot", string="Situation de fin", readonly=True
    )
    rate_start = fields.Float(related="snapshot_start_id.rate", string="Conformité au début (%)")
    rate_end = fields.Float(related="snapshot_end_id.rate", string="Conformité à la fin (%)")
    rate_delta = fields.Float(compute="_compute_delta", string="Évolution (points)", digits=(5, 1))
    attachment_id = fields.Many2one("ir.attachment", string="PDF", readonly=True, copy=False)

    @api.model
    def _cm_period_dates(self, period, date_from=False, date_to=False):
        today = fields.Date.context_today(self)
        if period == "current":
            return quarter_start(today), today
        if period == "custom" and date_from and date_to:
            return date_from, date_to
        return last_quarter(today)

    @api.depends("period")
    def _compute_dates(self):
        for report in self:
            report.date_from, report.date_to = self._cm_period_dates(
                report.period, report.date_from, report.date_to
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not (vals.get("date_from") and vals.get("date_to")):
                start, end = self._cm_period_dates(
                    vals.get("period") or "last", vals.get("date_from"), vals.get("date_to")
                )
                vals.setdefault("date_from", start)
                vals.setdefault("date_to", end)
                vals["date_from"] = vals["date_from"] or start
                vals["date_to"] = vals["date_to"] or end
        return super().create(vals_list)

    @api.depends("date_from", "date_to")
    def _compute_name(self):
        for report in self:
            if not (report.date_from and report.date_to):
                report.name = _("Rapport de conformité au collège")
            elif report.date_from == quarter_start(report.date_from) and (
                report.date_to == quarter_start(report.date_from) + relativedelta(months=3, days=-1)
            ):
                report.name = _("Conformité du parc – %s", quarter_label(report.date_from))
            else:
                report.name = _(
                    "Conformité du parc – du %(start)s au %(end)s",
                    start=report.date_from.strftime("%d/%m/%Y"),
                    end=report.date_to.strftime("%d/%m/%Y"),
                )

    @api.depends("snapshot_start_id.rate", "snapshot_end_id.rate")
    def _compute_delta(self):
        for report in self:
            report.rate_delta = (
                report.snapshot_end_id.rate - report.snapshot_start_id.rate
                if report.snapshot_start_id and report.snapshot_end_id else 0.0
            )

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for report in self:
            if report.date_from and report.date_to and report.date_from > report.date_to:
                raise UserError(_("La date de début doit précéder la date de fin."))

    # ------------------------------------------------------------------
    def _cm_prepare(self):
        """Situations au début et à la fin de la période (gardées dans l'historique)."""
        Snapshot = self.env["cm.compliance.snapshot"]
        today = fields.Date.context_today(self)
        for report in self:
            end = min(report.date_to, today)
            report.write({
                "snapshot_start_id": Snapshot._cm_get(report.date_from - timedelta(days=1)).id,
                "snapshot_end_id": Snapshot._cm_get(end).id,
            })

    def _cm_report_data(self):
        """Tout ce que le PDF affiche, calculé au moment de la génération."""
        self.ensure_one()
        start, end = self.snapshot_start_id, self.snapshot_end_id
        end_day = end.date
        date_from = self.date_from
        building_ids = end.line_ids.building_id.ids
        start_lines = {line.building_id.id: line for line in start.line_ids}

        rows = []
        for line in end.line_ids.sorted(lambda l: (l.rate, l.building_id.name or "")):
            before = start_lines.get(line.building_id.id)
            rows.append({
                "line": line,
                "rate_start": before.rate if before else None,
                "delta": (line.rate - before.rate) if before else None,
            })

        live = end.method == "live"
        attention, upcoming = [], []
        horizon = end_day + relativedelta(months=3)
        elements = self.env["cm.element"].search(
            [("building_id", "in", building_ids), ("active", "=", True)]
        )
        for element in elements:
            state, valid_until = (
                (element.state, element.valid_until) if live else element._cm_state_at(end_day)
            )
            if state in ("expired", "ko", "missing"):
                attention.append({"element": element, "state": state, "valid_until": valid_until})
            elif valid_until and end_day < valid_until <= horizon and state in ("valid", "soon"):
                upcoming.append({"element": element, "valid_until": valid_until})
        attention.sort(key=lambda a: (-STATE_SEVERITY[a["state"]], a["element"].building_id.name or "",
                                      a["element"].display_name or ""))
        upcoming.sort(key=lambda u: (u["valid_until"], u["element"].building_id.name or ""))

        start_dt = datetime.combine(date_from, time.min)
        end_dt = datetime.combine(end_day, time.max)
        Remark = self.env["cm.remark"]
        domain = [("building_id", "in", building_ids)]
        new_remarks = Remark.search(domain + [("create_date", ">=", start_dt), ("create_date", "<=", end_dt)])
        lifted = Remark.search(domain + [("state", "=", "lifted"), ("lifted_date", ">=", date_from),
                                         ("lifted_date", "<=", end_day)])
        controls = self.env["cm.control"].search(
            [("building_id", "in", building_ids), ("state", "=", "done"),
             ("date", ">=", date_from), ("date", "<=", end_day)]
        )
        late_remarks = self.env["cm.compliance.snapshot"]._cm_remarks_at(building_ids, end_day).filtered(
            lambda r: r.deadline and r.deadline < end_day
        ).sorted(lambda r: (-int(r.priority or 0), r.deadline))

        def delta(field):
            return end[field] - start[field]

        states = dict(STATE_SELECTION)
        return {
            "start": start,
            "end": end,
            "rows": rows,
            "attention": attention,
            "upcoming": upcoming,
            "horizon": horizon,
            "late_remarks": late_remarks,
            "controls_done": controls,
            "new_remarks": new_remarks,
            "lifted_remarks": lifted,
            "delta": {
                key: delta(key) for key in (
                    "rate", "ok_count", "expired_count", "ko_count", "missing_count",
                    "open_remark_count", "late_remark_count", "applicable_count",
                )
            },
            "state_labels": states,
            "rebuilt": start.method == "rebuilt" or end.method == "rebuilt",
        }

    def action_generate(self):
        """Calcule les situations, génère le PDF et le garde dans la discussion."""
        self.ensure_one()
        self._cm_prepare()
        report = self.env["ir.actions.report"]
        content, fmt = report._render_qweb_pdf(
            "conformite_maintenance.action_report_college", self.ids
        )
        if fmt != "pdf":
            raise UserError(_("Le rapport n'a pas pu être généré en PDF."))
        attachment = self.env["ir.attachment"].create({
            "name": f"{self.name}.pdf",
            "raw": content,
            "mimetype": "application/pdf",
            "res_model": self._name,
            "res_id": self.id,
        })
        self.message_post(
            body=_("Rapport généré (conformité %(rate)s %%).", rate=self.snapshot_end_id.rate),
            attachment_ids=attachment.ids,
        )
        self.write({"attachment_id": attachment.id, "state": "done"})
        return self.action_download()

    def action_download(self):
        self.ensure_one()
        if not self.attachment_id:
            return self.action_generate()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}?download=true",
            "target": "self",
        }

    def action_reset(self):
        self.write({"state": "draft"})
        return True
