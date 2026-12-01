import io
import json
from unittest.mock import MagicMock, patch

from reportlab.pdfgen import canvas

from odoo.tests import HttpCase, tagged

from .common import CmCommon


def _make_pdf(pages=1):
    """Petit PDF valide, généré pour les tests."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for number in range(pages):
        pdf.drawString(72, 720, f"Rapport de test, page {number + 1}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


PDF = _make_pdf()
REQUEST = "odoo.addons.conformite_maintenance.models.cm_paperless.requests.request"


class FakePaperless:
    """Imite les réponses de l'API Paperless-ngx utilisées par le module."""

    def __init__(self):
        self.documents = {}
        self.posted = []
        self.bulk = []
        self.named = {
            "document_types": {1: "Rapport de contrôle", 2: "Facture"},
            "correspondents": {7: "Extinctor SRL"},
            "tags": {},
        }
        self.fields = [
            {"id": 1, "name": "Bâtiment", "data_type": "string", "extra_data": {}},
            {
                "id": 2,
                "name": "Élément",
                "data_type": "select",
                "extra_data": {"select_options": [{"id": "abc", "label": "T-EXT"}, {"id": "def", "label": "T-RGIE"}]},
            },
            {"id": 3, "name": "Date de prestation", "data_type": "date", "extra_data": {}},
        ]

    def add(self, doc_id, building, element_option, date="2026-11-02", doc_type=1):
        self.documents[doc_id] = {
            "id": doc_id,
            "title": f"Rapport {doc_id}",
            "created": "2026-11-05T10:00:00+01:00",
            "modified": f"2026-11-05T10:00:{doc_id:02d}+01:00",
            "document_type": doc_type,
            "correspondent": 7,
            "custom_fields": [
                {"field": 1, "value": building},
                {"field": 2, "value": element_option},
                {"field": 3, "value": date},
            ],
        }

    def _named(self, endpoint, method, path, params, body):
        store = self.named[endpoint]
        parts = path.strip("/").split("/")
        if method == "POST":
            new_id = max(store, default=0) + 1
            store[new_id] = body["name"]
            return {"id": new_id, "name": body["name"]}
        if len(parts) == 3:
            record_id = int(parts[2])
            return {"id": record_id, "name": store.get(record_id, "")}
        name = (params or {}).get("name__iexact")
        results = [
            {"id": key, "name": value}
            for key, value in store.items()
            if not name or value.casefold() == name.casefold()
        ]
        return {"results": results, "next": None}

    def __call__(self, method, url, headers=None, timeout=None, **kwargs):
        response = MagicMock()
        response.raise_for_status.return_value = None
        path = url.split("://", 1)[-1].split("/", 1)[-1]
        path = "/" + path.split("?")[0]
        params = kwargs.get("params") or {}
        body = kwargs.get("json")
        data = None
        endpoint = path.strip("/").split("/")[1] if path.startswith("/api/") else ""
        if endpoint in self.named:
            data = self._named(endpoint, method, path, params, body)
        elif path == "/api/custom_fields/" and method == "POST":
            data = dict(body, id=len(self.fields) + 1)
            for index, option in enumerate((data.get("extra_data") or {}).get("select_options") or []):
                option.setdefault("id", f"opt{data['id']}_{index}")
            self.fields.append(data)
        elif path.startswith("/api/custom_fields/") and method == "PATCH":
            field_id = int(path.strip("/").split("/")[-1])
            field = next(f for f in self.fields if f["id"] == field_id)
            for index, option in enumerate(body["extra_data"]["select_options"]):
                option.setdefault("id", f"opt{field_id}_{index}")
            field["extra_data"] = body["extra_data"]
            data = field
        elif path == "/api/custom_fields/":
            data = {"results": self.fields, "next": None}
        elif path == "/api/documents/bulk_edit/":
            self.bulk.append(body)
            data = {"result": "OK"}
        elif path == "/api/documents/":
            docs = sorted(self.documents.values(), key=lambda d: d["modified"])
            if params.get("modified__gt"):
                docs = [d for d in docs if d["modified"] > params["modified__gt"]]
            data = {"results": docs, "next": None}
        elif path == "/api/documents/post_document/":
            self.posted.append(kwargs)
            response.text = '"1234-task"'
        elif path == "/api/tasks/":
            data = [{"task_id": params.get("task_id"), "status": "SUCCESS", "related_document": "99"}]
        elif path.endswith("/download/"):
            response.content = PDF
        elif path.startswith("/api/documents/"):
            doc_id = int(path.strip("/").split("/")[-1])
            data = self.documents[doc_id]
        response.json.return_value = data
        return response


@tagged("post_install", "-at_install")
class TestPaperless(CmCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        for key, value in {
            "enabled": "True",
            "url": "https://paperless.test",
            "token": "secret-token",
            "webhook_secret": "s3cret",
        }.items():
            params.set_param("conformite_maintenance.paperless_" + key, value)
        cls.env["res.partner"].create({"name": "Extinctor SRL", "is_company": True})

    def test_extract_id(self):
        service = self.env["cm.paperless"]
        self.assertEqual(service._cm_extract_id({"document_id": "12"}), 12)
        self.assertEqual(service._cm_extract_id({"doc_url": "https://p.test/documents/34/details"}), 34)
        self.assertEqual(service._cm_extract_id({"document": {"id": 5}}), 5)
        self.assertFalse(service._cm_extract_id({"title": "rien"}))

    def test_sync_matches_and_proposes_control(self):
        fake = FakePaperless()
        fake.add(10, "BT", "abc")  # bâtiment par son code, élément par liste de choix
        fake.add(11, "Inconnu", "def")
        fake.add(12, "BT", "def", doc_type=2)  # une facture : ignorée
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        Document = self.env["cm.paperless.document"]
        linked = Document.search([("paperless_id", "=", 10)])
        self.assertEqual(linked.state, "linked")
        control = linked.control_id
        self.assertEqual(control.state, "proposed")
        self.assertEqual(control.element_id, self.element(self.type_equipment))
        self.assertEqual(str(control.date), "2026-11-02")
        self.assertEqual(control.provider_id.name, "Extinctor SRL")
        self.assertEqual(control.message_main_attachment_id.mimetype, "application/pdf")
        self.assertEqual(control.message_main_attachment_id.raw, PDF)
        self.assertEqual(self.element(self.type_equipment).state, "missing", "Rien n'est prouvé avant validation.")
        control.action_done()
        self.assertNotEqual(self.element(self.type_equipment).state, "missing")

        unknown = Document.search([("paperless_id", "=", 11)])
        self.assertEqual(unknown.state, "ignored", "Ni bâtiment ni équipement : simple document.")
        self.assertTrue(unknown.match_note)
        invoice = Document.search([("paperless_id", "=", 12)])
        self.assertEqual(invoice.state, "to_link", "Bâtiment reconnu, mais une facture : à la main.")
        self.assertEqual(invoice.building_id, self.building)
        self.assertFalse(invoice.control_id)

        # Rattachement à la main
        unknown.element_id = self.element(self.type_building)
        with patch(REQUEST, side_effect=fake):
            unknown.action_link()
        self.assertEqual(unknown.state, "linked")
        self.assertEqual(unknown.control_id.element_id, self.element(self.type_building))

        # Une nouvelle synchronisation ne recrée rien.
        count = self.env["cm.control"].search_count([("source", "=", "paperless")])
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        self.assertEqual(self.env["cm.control"].search_count([("source", "=", "paperless")]), count)

    def test_webhook_marks_pending(self):
        record = self.env["cm.paperless"]._cm_handle_webhook({"doc_url": "/documents/77/details"})
        self.assertEqual(record.state, "pending")
        fake = FakePaperless()
        fake.add(77, "BT", "def")
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        self.assertEqual(record.state, "linked")
        self.assertEqual(record.control_id.element_id, self.element(self.type_building))

    def test_upload_and_resolve(self):
        element = self.element(self.type_building)
        control = self.env["cm.control"].create({"element_id": element.id})
        attachment = self.env["ir.attachment"].create(
            {"name": "rapport.pdf", "raw": PDF, "mimetype": "application/pdf",
             "res_model": "cm.control", "res_id": control.id}
        )
        control.message_post(body="Rapport", attachment_ids=attachment.ids)
        fake = FakePaperless()
        with patch(REQUEST, side_effect=fake):
            control.action_send_to_paperless()
            self.assertEqual(control.paperless_task_id, "1234-task")
            self.assertEqual(fake.posted[0]["data"]["document_type"], 1)
            self.env["cm.paperless"]._cm_resolve_uploads()
        self.assertEqual(control.paperless_document_id, 99)
        self.assertEqual(
            self.env["cm.paperless.document"].search([("paperless_id", "=", 99)]).control_id, control
        )


@tagged("post_install", "-at_install")
class TestPaperlessWebhook(HttpCase):
    def test_webhook_secret(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "conformite_maintenance.paperless_webhook_secret", "s3cret"
        )
        url = "/conformite/paperless/webhook"
        headers = {"Content-Type": "application/json"}
        response = self.url_open(url, data=json.dumps({"document_id": 5}), headers=headers)
        self.assertEqual(response.status_code, 403)
        headers["X-Cm-Secret"] = "s3cret"
        response = self.url_open(url, data=json.dumps({"document_id": 5}), headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["document"], 5)
        self.assertEqual(
            self.env["cm.paperless.document"].search([("paperless_id", "=", 5)]).state, "pending"
        )


@tagged("post_install", "-at_install")
class TestPaperlessButton(CmCommon):
    def test_sync_button_from_list(self):
        """Le bouton « Synchroniser maintenant » de la liste reçoit des ids (même vides)."""
        documents = self.env["cm.paperless.document"]
        with patch(REQUEST, side_effect=FakePaperless()):
            self.env["ir.config_parameter"].sudo().set_param(
                "conformite_maintenance.paperless_enabled", "False"
            )
            action = documents.browse([]).action_sync_now()
        self.assertEqual(action["tag"], "reload")


@tagged("post_install", "-at_install")
class TestPaperlessLists(CmCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        for key, value in {"enabled": "True", "url": "https://paperless.test", "token": "t"}.items():
            params.set_param("conformite_maintenance.paperless_" + key, value)
        cls.env["res.partner"].create({"name": "Extinctor SRL", "is_company": True})

    def test_push_lists_and_write_back(self):
        fake = FakePaperless()
        with patch(REQUEST, side_effect=fake):
            message = self.env["cm.paperless"].cm_push_lists()
        self.assertIn("Bâtiment", message)
        # « Bâtiment » existait en texte : gardé tel quel ; « Élément » complété ; « Équipement » créé
        element = next(f for f in fake.fields if f["name"] == "Élément")
        labels = [o["label"] for o in element["extra_data"]["select_options"]]
        self.assertIn("T-EXT", labels)
        self.assertIn("T-EVAC · Test évacuation", labels)
        self.assertTrue(any(f["name"] == "Équipement" for f in fake.fields))
        self.assertIn("Conformité", fake.named["tags"].values())
        # Un deuxième envoi ne duplique rien
        count = len(element["extra_data"]["select_options"])
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"].cm_push_lists()
        self.assertEqual(len(element["extra_data"]["select_options"]), count)

        # Document non reconnu, rattaché à la main dans Odoo → classé dans Paperless
        fake.add(40, "Inconnu", "def")
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
            document = self.env["cm.paperless.document"].search([("paperless_id", "=", 40)])
            self.assertEqual(document.state, "ignored")
            document.element_id = self.element(self.type_equipment)
            document.action_link()
        methods = [call["method"] for call in fake.bulk if call["documents"] == [40]]
        self.assertEqual(
            methods, ["modify_custom_fields", "set_document_type", "set_correspondent", "modify_tags"]
        )
        correspondent = next(c for c in fake.bulk if c["method"] == "set_correspondent")
        self.assertEqual(correspondent["parameters"]["correspondent"], 7, "Extinctor SRL déjà dans Paperless")
        values = next(c for c in fake.bulk if c["method"] == "modify_custom_fields")["parameters"]["add_custom_fields"]
        option_id = next(
            o["id"] for o in element["extra_data"]["select_options"] if o["label"] == "T-EXT · Test extincteurs"
        )
        self.assertEqual(values["2"], option_id)
        self.assertEqual(values["1"], "BT · Bâtiment test")

    def test_label_matching(self):
        Document = self.env["cm.paperless.document"]
        self.assertEqual(
            Document._cm_candidates("BT · Bâtiment test"), ["BT · Bâtiment test", "BT", "Bâtiment test"]
        )
        document = Document.create(
            {"paperless_id": 501, "building_value": "BT · Bâtiment test", "element_value": "T-RGIE · Test RGIE"}
        )
        self.assertEqual(document._cm_find_building(), self.building)
        self.assertEqual(document._cm_find_type(), self.type_building)


@tagged("post_install", "-at_install")
class TestPaperlessCorrespondents(CmCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        for key, value in {"enabled": "True", "url": "https://paperless.test", "token": "t"}.items():
            params.set_param("conformite_maintenance.paperless_" + key, value)
        role = cls.env.ref("conformite_maintenance.partner_role_control_body")
        cls.pro = cls.env["res.partner"].create(
            {"name": "Pro Control", "is_company": True, "cm_role_ids": [(4, role.id)]}
        )
        cls.extinctor = cls.env["res.partner"].create(
            {"name": "Extinctor SRL", "is_company": True, "cm_role_ids": [(4, role.id)]}
        )

    def test_contacts_sent_as_correspondents_and_recognised(self):
        fake = FakePaperless()
        with patch(REQUEST, side_effect=fake):
            message = self.env["cm.paperless"].cm_push_lists()
        self.assertIn("Correspondants", message)
        self.assertIn("Pro Control", fake.named["correspondents"].values())
        self.assertEqual(self.extinctor.cm_paperless_correspondent_id, 7, "Nom existant réutilisé")
        pro_id = self.pro.cm_paperless_correspondent_id
        self.assertTrue(pro_id)
        # Un rapport envoyé par Pro Control : expéditeur et prestataire de l'intervention
        fake.add(60, "BT", "abc")
        fake.documents[60]["correspondent"] = pro_id
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        document = self.env["cm.paperless.document"].search([("paperless_id", "=", 60)])
        self.assertEqual(document.partner_id, self.pro)
        self.assertEqual(document.control_id.provider_id, self.pro)


@tagged("post_install", "-at_install")
class TestPaperlessEquipmentDocuments(CmCommon):
    """Documents étiquetés « Contrat » ou « Documentation » : vers l'équipement, pas d'intervention."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        for key, value in {"enabled": "True", "url": "https://paperless.test", "token": "t"}.items():
            params.set_param("conformite_maintenance.paperless_" + key, value)
        cls.extinctor = cls.env["res.partner"].create({"name": "Extinctor SRL", "is_company": True})

    def _fake(self):
        fake = FakePaperless()
        fake.named["tags"] = {5: "Contrat", 6: "Documentation"}
        fake.fields.append({"id": 4, "name": "Équipement", "data_type": "string", "extra_data": {}})
        fake.fields.append({"id": 5, "name": "Valide jusqu'au", "data_type": "date", "extra_data": {}})
        return fake

    def _add(self, fake, doc_id, tag_id, equipment="Extincteurs RDC", title=None, valid_until=None):
        fake.add(doc_id, "BT", "abc")  # type « Rapport de contrôle » et élément renseigné : ignorés
        doc = fake.documents[doc_id]
        doc["tags"] = [tag_id]
        if title:
            doc["title"] = title
        if equipment:
            doc["custom_fields"].append({"field": 4, "value": equipment})
        if valid_until:
            doc["custom_fields"].append({"field": 5, "value": valid_until})

    def test_contract_and_documentation(self):
        fake = self._fake()
        self._add(fake, 70, 5, title="Contrat d'entretien extincteurs", valid_until="2029-12-31")
        self._add(fake, 71, 6, title="Fiche technique extincteur P6")
        self._add(fake, 72, 6, equipment=None, title="Mode d'emploi centrale")
        controls_before = self.env["cm.control"].search_count([])
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        self.assertEqual(self.env["cm.control"].search_count([]), controls_before,
                         "Aucune intervention pour un contrat ou une documentation.")
        Document = self.env["cm.paperless.document"]

        contract = Document.search([("paperless_id", "=", 70)])
        self.assertEqual(contract.kind, "contract")
        self.assertEqual(contract.state, "linked")
        maintenance_contract = contract.contract_id
        self.assertEqual(maintenance_contract.equipment_ids, self.equipment)
        self.assertEqual(maintenance_contract.partner_id, self.extinctor)
        self.assertEqual(str(maintenance_contract.date_start), "2026-11-02")
        self.assertEqual(str(maintenance_contract.date_end), "2029-12-31")
        self.assertEqual(maintenance_contract.paperless_document_id, 70)
        self.assertTrue(maintenance_contract.message_main_attachment_id)
        self.assertIn(maintenance_contract, self.equipment.cm_contract_ids)
        self.assertFalse(contract.element_id)
        self.assertFalse(contract.equipment_document_id)

        datasheet = Document.search([("paperless_id", "=", 71)])
        self.assertEqual(datasheet.kind, "documentation")
        self.assertEqual(datasheet.equipment_document_id.doc_type, "datasheet")

        manual = Document.search([("paperless_id", "=", 72)])
        self.assertEqual(manual.state, "to_link", "Pas d'équipement reconnu : à choisir.")
        self.assertEqual(manual.building_id, self.building)
        self.assertIn("équipement", manual.match_note)
        manual.equipment_id = self.equipment
        with patch(REQUEST, side_effect=fake):
            manual.action_link()
        self.assertEqual(manual.state, "linked")
        self.assertEqual(manual.equipment_document_id.doc_type, "manual")

        # Une nouvelle synchronisation ne crée rien de plus.
        count = self.env["cm.equipment.document"].search_count([])
        contracts = self.env["cm.contract"].search_count([])
        with patch(REQUEST, side_effect=fake):
            self.env["cm.paperless"]._cm_sync()
        self.assertEqual(self.env["cm.equipment.document"].search_count([]), count)
        self.assertEqual(self.env["cm.contract"].search_count([]), contracts)

        # Non avenu : le contrat créé depuis Paperless est retiré.
        contract.action_ignore()
        self.assertFalse(maintenance_contract.exists())
        self.assertEqual(contract.state, "ignored")

    def test_push_lists_creates_tags(self):
        fake = FakePaperless()
        with patch(REQUEST, side_effect=fake):
            message = self.env["cm.paperless"].cm_push_lists()
        self.assertIn("Contrat", fake.named["tags"].values())
        self.assertIn("Documentation", fake.named["tags"].values())
        self.assertIn("Documentation", message)
        self.assertIn("Dépannage", fake.named["tags"].values())
