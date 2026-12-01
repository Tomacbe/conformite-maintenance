# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Échanges avec Paperless-ngx (API REST, jeton d'authentification).

Paperless reste la GED ; Odoo garde le lien et une copie figée du rapport
au moment où un contrôle est proposé.
"""
import logging
import re

import requests

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

PARAM = "conformite_maintenance.paperless_"
DOC_URL_RE = re.compile(r"/documents/(\d+)")
TIMEOUT = 30


def normalize(text):
    return (text or "").strip().casefold()


class CmPaperless(models.AbstractModel):
    _name = "cm.paperless"
    _description = "Service Paperless-ngx"

    # ------------------------------------------------------------------
    # Configuration et HTTP
    # ------------------------------------------------------------------
    @api.model
    def _cm_param(self, key, default=""):
        return self.env["ir.config_parameter"].sudo().get_param(PARAM + key, default) or default

    @api.model
    def _cm_enabled(self):
        return bool(
            self._cm_param("enabled") not in ("", "False", "0")
            and self._cm_param("url")
            and self._cm_param("token")
        )

    @api.model
    def _cm_document_types(self):
        return [
            normalize(name)
            for name in self._cm_param("document_types", "Rapport de contrôle").split(",")
            if name.strip()
        ]

    @api.model
    def _cm_kind_tags(self):
        """Étiquettes Paperless qui désignent un contrat ou de la documentation d'équipement."""
        return {
            "contract": self._cm_param("tag_contract", "Contrat"),
            "documentation": self._cm_param("tag_documentation", "Documentation"),
            "repair": self._cm_param("tag_repair", "Dépannage"),
        }

    @api.model
    def _cm_kind(self, tags_value):
        """« control » (rapport de contrôle), « contract », « documentation » ou « repair »."""
        tags = {normalize(tag) for tag in (tags_value or "").split(",") if tag.strip()}
        for kind, tag in self._cm_kind_tags().items():
            if tag and normalize(tag) in tags:
                return kind
        return "control"

    @api.model
    def _cm_request(self, method, path, **kwargs):
        base = self._cm_param("url").rstrip("/")
        if not base:
            raise UserError(_("Renseignez l'adresse de Paperless dans les réglages."))
        url = path if path.startswith("http") else f"{base}{path}"
        headers = {
            "Authorization": f"Token {self._cm_param('token')}",
            "Accept": "application/json",
        }
        try:
            response = requests.request(method, url, headers=headers, timeout=TIMEOUT, **kwargs)
            response.raise_for_status()
        except requests.RequestException as error:
            raise UserError(_("Paperless ne répond pas correctement : %s", error)) from error
        return response

    @api.model
    def _cm_get(self, path, params=None):
        return self._cm_request("GET", path, params=params).json()

    @api.model
    def _cm_iter(self, path, params=None):
        """Parcourt une liste paginée de l'API."""
        data = self._cm_get(path, params)
        while True:
            yield from data.get("results", [])
            if not data.get("next"):
                break
            data = self._cm_get(data["next"])

    # ------------------------------------------------------------------
    # Lecture des métadonnées
    # ------------------------------------------------------------------
    @api.model
    def _cm_custom_field_defs(self):
        return {
            item["id"]: item for item in self._cm_iter("/api/custom_fields/", {"page_size": 100})
        }

    @api.model
    def _cm_name(self, endpoint, record_id, cache):
        if not record_id:
            return ""
        key = (endpoint, record_id)
        if key not in cache:
            try:
                cache[key] = self._cm_get(f"/api/{endpoint}/{record_id}/").get("name", "")
            except UserError:
                cache[key] = ""
        return cache[key]

    @staticmethod
    def _cm_field_value(definition, value):
        """Valeur lisible d'un champ personnalisé (gère les listes de choix)."""
        if value in (None, ""):
            return ""
        if definition.get("data_type") == "select":
            options = (definition.get("extra_data") or {}).get("select_options") or []
            for index, option in enumerate(options):
                if isinstance(option, dict):
                    if str(option.get("id")) == str(value):
                        return option.get("label", "")
                elif str(index) == str(value):
                    return option
        return str(value)

    @api.model
    def _cm_parse_document(self, doc, defs, cache):
        custom = {}
        for item in doc.get("custom_fields") or []:
            definition = defs.get(item.get("field"), {})
            if definition:
                custom[normalize(definition.get("name"))] = self._cm_field_value(
                    definition, item.get("value")
                )

        def field(key, default):
            return custom.get(normalize(self._cm_param(key, default)), "")

        tags = [self._cm_name("tags", tag_id, cache) for tag_id in doc.get("tags") or []]
        return {
            "paperless_id": doc["id"],
            "tags_value": ", ".join(tag for tag in tags if tag),
            "title": doc.get("title") or "",
            "created_date": (doc.get("created") or "")[:10] or False,
            "document_type_name": self._cm_name("document_types", doc.get("document_type"), cache),
            "correspondent_name": self._cm_name("correspondents", doc.get("correspondent"), cache),
            "correspondent_paperless_id": doc.get("correspondent") or 0,
            "building_value": field("field_building", "Bâtiment"),
            "element_value": field("field_element", "Élément"),
            "equipment_value": field("field_equipment", "Équipement"),
            "date_value": field("field_date", "Date de prestation")[:10] or False,
            "valid_until_value": field("field_valid_until", "Valide jusqu'au")[:10] or False,
        }

    @api.model
    def _cm_store(self, values):
        """Crée ou met à jour la fiche « document Paperless » puis tente le rattachement."""
        Document = self.env["cm.paperless.document"]
        record = Document.search([("paperless_id", "=", values["paperless_id"])], limit=1)
        types = self._cm_document_types()
        followed = not types or normalize(values["document_type_name"]) in types
        if record and (record.state == "linked" or record.ignore_manual):
            record.write(values)
            return record
        values.update(state="to_link", match_note=False, kind=self._cm_kind(values.get("tags_value")))
        if record:
            record.write(values)
        else:
            record = Document.create(values)
        record._cm_try_match(followed=followed)
        return record

    @api.model
    def _cm_import_document(self, paperless_id, defs=None, cache=None):
        defs = defs if defs is not None else self._cm_custom_field_defs()
        cache = cache if cache is not None else {}
        doc = self._cm_get(f"/api/documents/{paperless_id}/")
        return self._cm_store(self._cm_parse_document(doc, defs, cache))

    @api.model
    def _cm_download(self, paperless_id):
        return self._cm_request("GET", f"/api/documents/{paperless_id}/download/").content

    # ------------------------------------------------------------------
    # Synchronisation (cron, webhook)
    # ------------------------------------------------------------------
    @api.model
    def _cm_sync(self):
        if not self._cm_enabled():
            return
        defs, cache = self._cm_custom_field_defs(), {}
        Document = self.env["cm.paperless.document"]
        for record in Document.search([("state", "=", "pending")]):
            try:
                self._cm_import_document(record.paperless_id, defs, cache)
            except UserError as error:
                record.match_note = str(error)
        last_sync = self._cm_param("last_sync")
        params = {"ordering": "modified", "page_size": 100}
        if last_sync:
            params["modified__gt"] = last_sync
        newest = last_sync
        for doc in self._cm_iter("/api/documents/", params):
            self._cm_store(self._cm_parse_document(doc, defs, cache))
            newest = max(newest or "", doc.get("modified") or "")
        if newest:
            self.env["ir.config_parameter"].sudo().set_param(PARAM + "last_sync", newest)
        self._cm_resolve_uploads()

    @api.model
    def _cm_resolve_uploads(self):
        """Relie les rapports envoyés depuis Odoo au document créé par Paperless."""
        controls = self.env["cm.control"].search(
            [("paperless_task_id", "!=", False), ("paperless_document_id", "=", 0)]
        )
        for control in controls:
            tasks = self._cm_get("/api/tasks/", {"task_id": control.paperless_task_id})
            task = tasks[0] if isinstance(tasks, list) and tasks else {}
            document_id = task.get("related_document")
            if document_id:
                control.paperless_document_id = int(document_id)
                self._cm_safe_write_back(control)
                existing = self.env["cm.paperless.document"].search(
                    [("paperless_id", "=", int(document_id))]
                )
                values = {"state": "linked", "control_id": control.id, "element_id": control.element_id.id}
                if existing:
                    existing.write(values)
                else:
                    self.env["cm.paperless.document"].create(
                        dict(values, paperless_id=int(document_id), title=control.name)
                    )

    @api.model
    def _cm_extract_id(self, payload):
        if not isinstance(payload, dict):
            return False
        for key in ("document_id", "doc_id", "id"):
            value = payload.get(key)
            if str(value or "").isdigit():
                return int(value)
        document = payload.get("document")
        if isinstance(document, dict) and str(document.get("id") or "").isdigit():
            return int(document["id"])
        for key in ("doc_url", "document_url", "url"):
            match = DOC_URL_RE.search(str(payload.get(key) or ""))
            if match:
                return int(match.group(1))
        return False

    @api.model
    def _cm_handle_webhook(self, payload):
        """Note le document à importer et réveille la synchronisation (réponse rapide)."""
        paperless_id = self._cm_extract_id(payload)
        if not paperless_id:
            return False
        Document = self.env["cm.paperless.document"]
        record = Document.search([("paperless_id", "=", paperless_id)], limit=1)
        if not record:
            record = Document.create({"paperless_id": paperless_id, "state": "pending"})
        elif record.state in ("to_link", "ignored") and not record.ignore_manual:
            record.state = "pending"
        cron = self.env.ref("conformite_maintenance.ir_cron_paperless_sync", raise_if_not_found=False)
        if cron:
            cron._trigger()
        return record

    # ------------------------------------------------------------------
    # Envoi Odoo → Paperless
    # ------------------------------------------------------------------
    @api.model
    def _cm_document_type_id(self):
        names = [n.strip() for n in self._cm_param("document_types", "Rapport de contrôle").split(",")]
        if not names or not names[0]:
            return False
        data = self._cm_get("/api/document_types/", {"name__iexact": names[0]})
        results = data.get("results") or []
        return results[0]["id"] if results else False

    @api.model
    def _upload_control(self, control, attachment):
        if not self._cm_enabled():
            raise UserError(_("L'intégration Paperless n'est pas activée."))
        data = {
            "title": f"{control.name} · {control.control_type_id.name} · {control.building_id.name}",
            "created": fields.Date.to_string(control.date),
        }
        type_id = self._cm_document_type_id()
        if type_id:
            data["document_type"] = type_id
        response = self._cm_request(
            "POST",
            "/api/documents/post_document/",
            data=data,
            files={"document": (attachment.name, attachment.raw, attachment.mimetype)},
        )
        task_id = response.text.strip().strip('"')
        control.paperless_task_id = task_id
        return task_id

    # ------------------------------------------------------------------
    # Listes Odoo → Paperless (bâtiments, modèles de contrôle, prestataires)
    # ------------------------------------------------------------------
    LABEL_SEP = " · "

    @api.model
    def _cm_building_label(self, building):
        return f"{building.code}{self.LABEL_SEP}{building.name}" if building.code else building.name

    @api.model
    def _cm_type_label(self, control_type):
        return f"{control_type.code}{self.LABEL_SEP}{control_type.name}"

    @api.model
    def _cm_find_named(self, endpoint, name):
        data = self._cm_get(f"/api/{endpoint}/", {"name__iexact": name})
        results = data.get("results") or []
        return results[0] if results else None

    @api.model
    def _cm_ensure_named(self, endpoint, name, values=None):
        """Trouve ou crée un objet nommé (type de document, étiquette, correspondant)."""
        found = self._cm_find_named(endpoint, name)
        if found:
            return found, False
        response = self._cm_request("POST", f"/api/{endpoint}/", json=dict(values or {}, name=name))
        return response.json(), True

    @api.model
    def _cm_field_by_name(self, defs, name):
        for definition in defs.values():
            if normalize(definition.get("name")) == normalize(name):
                return definition
        return None

    @api.model
    def _cm_ensure_field(self, defs, name, data_type, labels=None):
        """Crée le champ personnalisé, ou complète ses choix ; ne retire jamais un choix."""
        definition = self._cm_field_by_name(defs, name)
        if not definition:
            values = {"name": name, "data_type": data_type}
            if data_type == "select":
                values["extra_data"] = {"select_options": [{"label": label} for label in labels]}
            created = self._cm_request("POST", "/api/custom_fields/", json=values).json()
            defs[created["id"]] = created
            return "created", len(labels or [])
        if data_type != "select" or definition.get("data_type") != "select":
            return "kept", 0
        options = list((definition.get("extra_data") or {}).get("select_options") or [])
        known = {
            normalize(option["label"] if isinstance(option, dict) else option) for option in options
        }
        missing = [label for label in labels if normalize(label) not in known]
        if not missing:
            return "kept", 0
        options = [
            option if isinstance(option, dict) else {"label": option} for option in options
        ] + [{"label": label} for label in missing]
        updated = self._cm_request(
            "PATCH",
            f"/api/custom_fields/{definition['id']}/",
            json={"extra_data": dict(definition.get("extra_data") or {}, select_options=options)},
        ).json()
        defs[updated["id"]] = updated
        return "updated", len(missing)

    @api.model
    def _cm_correspondent_partners(self):
        """Contacts Odoo envoyés comme correspondants Paperless : contacts typés (organisme de
        contrôle, prestataire…), prestataires des interventions et sociétés des contrats."""
        Partner = self.env["res.partner"]
        partners = Partner.search([("cm_role_ids", "!=", False)])
        partners |= self.env["cm.control"].search([("provider_id", "!=", False)]).provider_id
        partners |= self.env["cm.equipment.document"].search([("partner_id", "!=", False)]).partner_id
        return partners.commercial_partner_id.filtered("name")

    @api.model
    def _cm_ensure_correspondent(self, partner):
        """Correspondant Paperless du contact (créé au besoin) ; le n° est gardé sur le contact."""
        partner = partner.commercial_partner_id
        if partner.cm_paperless_correspondent_id:
            return partner.cm_paperless_correspondent_id, False
        # « Auto » : Paperless apprend à reconnaître l'expéditeur sur les documents suivants.
        record, created = self._cm_ensure_named(
            "correspondents", partner.name, {"matching_algorithm": 6}
        )
        partner.sudo().cm_paperless_correspondent_id = record["id"]
        return record["id"], created

    @api.model
    def _cm_check_manager(self):
        if not self.env.user.has_group("conformite_maintenance.group_cm_manager"):
            raise AccessError(_("Réservé aux responsables de Conformité et maintenance."))

    @api.model
    def cm_sync_now(self):
        """Bouton « Synchroniser maintenant » des écrans."""
        self._cm_check_manager()
        self.sudo()._cm_sync()
        return True

    @api.model
    def cm_push_lists(self):
        """Envoie dans Paperless ce qu'il faut pour classer les rapports."""
        self._cm_check_manager()
        if not self._cm_enabled():
            raise UserError(_("L'intégration Paperless n'est pas activée."))
        buildings = self.env["cm.building"].search([])
        types = self.env["cm.control.type"].search([])
        defs = self._cm_custom_field_defs()
        lines = []
        doc_type = (self._cm_param("document_types", "Rapport de contrôle").split(",")[0]).strip()
        _record, created = self._cm_ensure_named("document_types", doc_type, {"matching_algorithm": 0})
        lines.append(_("Type de document « %s » : %s", doc_type, _("créé") if created else _("déjà présent")))
        _record, created = self._cm_ensure_named("tags", self._cm_param("tag", "Conformité"), {"matching_algorithm": 0})
        lines.append(_("Étiquette « %s » : %s", self._cm_param("tag", "Conformité"), _("créée") if created else _("déjà présente")))
        for tag_name in self._cm_kind_tags().values():
            if not tag_name:
                continue
            _record, created = self._cm_ensure_named("tags", tag_name, {"matching_algorithm": 0})
            lines.append(_("Étiquette « %s » : %s", tag_name, _("créée") if created else _("déjà présente")))
        for key, default, data_type, labels in (
            ("field_building", "Bâtiment", "select", [self._cm_building_label(b) for b in buildings]),
            ("field_element", "Élément", "select", [self._cm_type_label(t) for t in types]),
            ("field_equipment", "Équipement", "string", None),
            ("field_date", "Date de prestation", "date", None),
        ):
            name = self._cm_param(key, default)
            if data_type == "select" and not labels:
                continue
            state, added = self._cm_ensure_field(defs, name, data_type, labels)
            label = {"created": _("créé"), "updated": _("complété"), "kept": _("déjà à jour")}[state]
            lines.append(
                _("Champ « %s » : %s", name, label)
                + (_(" (%s choix ajoutés)", added) if added else "")
            )
        partners = self._cm_correspondent_partners()
        new_providers = 0
        for partner in partners:
            new_providers += int(self._cm_ensure_correspondent(partner)[1])
        lines.append(
            _("Correspondants (contacts Odoo) : %(new)s créés sur %(total)s",
              new=new_providers, total=len(partners))
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Rattachement fait dans Odoo → écrit dans Paperless
    # ------------------------------------------------------------------
    @api.model
    def _cm_option_id(self, definition, label):
        for option in (definition.get("extra_data") or {}).get("select_options") or []:
            if isinstance(option, dict) and normalize(option.get("label")) == normalize(label):
                return option.get("id")
        return None

    @api.model
    def _cm_write_back(self, control):
        """Classe le document Paperless d'un contrôle : type, champs, étiquette."""
        if self._cm_param("write_back", "yes") != "yes" or not control.paperless_document_id:
            return False
        doc_id = control.paperless_document_id
        defs = self._cm_custom_field_defs()
        values = {}
        wanted = (
            ("field_building", "Bâtiment", self._cm_building_label(control.building_id)),
            ("field_element", "Élément", self._cm_type_label(control.control_type_id)),
            ("field_equipment", "Équipement", control.equipment_id.name or False),
            ("field_date", "Date de prestation", fields.Date.to_string(control.date)),
        )
        for key, default, value in wanted:
            definition = self._cm_field_by_name(defs, self._cm_param(key, default))
            if not definition or not value:
                continue
            if definition.get("data_type") == "select":
                value = self._cm_option_id(definition, value)
                if not value:
                    continue
            values[str(definition["id"])] = value
        if values:
            self._cm_bulk_edit(doc_id, "modify_custom_fields",
                               {"add_custom_fields": values, "remove_custom_fields": []})
        type_name = (self._cm_param("document_types", "Rapport de contrôle").split(",")[0]).strip()
        doc_type = self._cm_find_named("document_types", type_name)
        if doc_type:
            self._cm_bulk_edit(doc_id, "set_document_type", {"document_type": doc_type["id"]})
        if control.provider_id:
            correspondent_id, _created = self._cm_ensure_correspondent(control.provider_id)
            self._cm_bulk_edit(doc_id, "set_correspondent", {"correspondent": correspondent_id})
        tag = self._cm_find_named("tags", self._cm_param("tag", "Conformité"))
        if tag:
            self._cm_bulk_edit(doc_id, "modify_tags", {"add_tags": [tag["id"]], "remove_tags": []})
        return True

    @api.model
    def _cm_write_back_equipment_document(self, document):
        """Contrat, documentation ou dépannage rattaché : bâtiment, équipement, société dans Paperless."""
        if self._cm_param("write_back", "yes") != "yes" or not document.paperless_document_id:
            return False
        doc_id = document.paperless_document_id
        if document._name == "maintenance.request":
            building, equipment, partner = (
                document.cm_building_id, document.equipment_id, document.cm_partner_id
            )
        else:
            building, equipment, partner = document.building_id, document.equipment_id, document.partner_id
        defs = self._cm_custom_field_defs()
        values = {}
        wanted = (
            ("field_building", "Bâtiment", self._cm_building_label(building) if building else False),
            ("field_equipment", "Équipement", equipment.name or False),
        )
        for key, default, value in wanted:
            definition = self._cm_field_by_name(defs, self._cm_param(key, default))
            if not definition or not value:
                continue
            if definition.get("data_type") == "select":
                value = self._cm_option_id(definition, value)
                if not value:
                    continue
            values[str(definition["id"])] = value
        if values:
            self._cm_bulk_edit(doc_id, "modify_custom_fields",
                               {"add_custom_fields": values, "remove_custom_fields": []})
        if partner:
            correspondent_id, _created = self._cm_ensure_correspondent(partner)
            self._cm_bulk_edit(doc_id, "set_correspondent", {"correspondent": correspondent_id})
        return True

    @api.model
    def _cm_bulk_edit(self, doc_id, method, parameters):
        return self._cm_request(
            "POST",
            "/api/documents/bulk_edit/",
            json={"documents": [doc_id], "method": method, "parameters": parameters},
        )

    @api.model
    def _cm_safe_write_back(self, control):
        if control._name in ("cm.equipment.document", "cm.contract", "maintenance.request"):
            try:
                return self._cm_write_back_equipment_document(control)
            except UserError as error:
                _logger.warning("Paperless : classement du document %s impossible : %s",
                                control.paperless_document_id, error)
                return False
        try:
            return self._cm_write_back(control)
        except UserError as error:
            _logger.warning("Paperless : classement du document %s impossible : %s",
                            control.paperless_document_id, error)
            control.message_post(body=_("Classement dans Paperless impossible : %s", error))
            return False
