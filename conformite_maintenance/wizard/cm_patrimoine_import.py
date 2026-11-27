# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Générer le patrimoine (bâtiments + équipements) depuis un fichier Excel ou CSV."""
import base64
import csv
import io
import unicodedata

from odoo import _, fields, models
from odoo.exceptions import UserError

# Colonne reconnue → en-têtes possibles (comparés sans accents ni majuscules).
COLUMNS = {
    "building": ["batiment", "nom batiment", "site", "nom du batiment"],
    "building_code": ["code batiment", "code", "code du batiment"],
    "street": ["adresse", "rue"],
    "zip": ["code postal", "cp"],
    "city": ["localite", "commune", "ville"],
    "section": ["section"],
    "usage": ["usage", "affectation"],
    "profile": ["profil", "type de batiment"],
    "equipment": ["equipement", "nom equipement"],
    "category": ["categorie", "type equipement", "type d equipement"],
    "quantity": ["quantite", "nombre", "qte"],
    "reference": ["reference", "repere", "n serie", "numero de serie"],
}
TEMPLATE_HEADERS = [
    "Bâtiment",
    "Code bâtiment",
    "Adresse",
    "Code postal",
    "Localité",
    "Section",
    "Usage",
    "Profil",
    "Équipement",
    "Catégorie",
    "Quantité",
    "Référence",
]


def simplify(text):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    text = text.lower().replace("'", " ").replace("°", " ").replace(".", " ")
    return " ".join(text.split())


class CmPatrimoineImport(models.TransientModel):
    _name = "cm.patrimoine.import"
    _description = "Générer le patrimoine"

    file = fields.Binary(string="Fichier (xlsx ou csv)")
    filename = fields.Char()
    generate_elements = fields.Boolean(
        string="Créer les contrôles", default=True
    )
    state = fields.Selection([("draft", "Fichier"), ("done", "Terminé")], default="draft")
    result = fields.Text(string="Résultat", readonly=True)
    template_file = fields.Binary(string="Modèle", readonly=True)
    template_filename = fields.Char(default="modele_patrimoine.xlsx")

    # ------------------------------------------------------------------
    def _read_rows(self):
        content = base64.b64decode(self.file or b"")
        if not content:
            raise UserError(_("Choisissez un fichier."))
        name = (self.filename or "").lower()
        if name.endswith((".xlsx", ".xlsm")):
            import openpyxl

            sheet = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
        elif name.endswith((".csv", ".txt")):
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = content.decode("latin-1")
            try:
                dialect = csv.Sniffer().sniff(text[:2048], delimiters=";,\t")
            except csv.Error:
                dialect = csv.excel
            rows = list(csv.reader(io.StringIO(text), dialect))
        else:
            raise UserError(_("Format non pris en charge : utilisez un fichier .xlsx ou .csv."))
        rows = [row for row in rows if any(str(cell or "").strip() for cell in row)]
        if not rows:
            raise UserError(_("Le fichier est vide."))
        return rows

    def _map_headers(self, header):
        mapping = {}
        for index, title in enumerate(header):
            key = simplify(title)
            for column, names in COLUMNS.items():
                if key in names and column not in mapping:
                    mapping[column] = index
                    break
        if "building" not in mapping and "building_code" not in mapping:
            raise UserError(
                self.env._(
                    "Colonne « Bâtiment » introuvable. Colonnes reconnues : %s",
                    ", ".join(TEMPLATE_HEADERS),
                )
            )
        return mapping

    def action_import(self):
        self.ensure_one()
        rows = self._read_rows()
        mapping = self._map_headers(rows[0])
        Building = self.env["cm.building"].with_context(cm_no_generate=True)
        Equipment = self.env["maintenance.equipment"].with_context(cm_no_generate=True)
        Category = self.env["maintenance.equipment.category"]
        Profile = self.env["cm.building.profile"]
        stats = dict.fromkeys(
            ("buildings_new", "buildings_upd", "equip_new", "equip_upd", "categories_new"), 0
        )
        touched = Building.browse()
        warnings = []

        for line_number, row in enumerate(rows[1:], start=2):

            def cell(column, row=row):
                index = mapping.get(column)
                if index is None or index >= len(row) or row[index] is None:
                    return ""
                value = row[index]
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                return str(value).strip()

            name, code = cell("building"), cell("building_code")
            if not (name or code):
                warnings.append(_("Ligne %s : bâtiment vide, ignorée.", line_number))
                continue
            building = Building.browse()
            if code:
                building = Building.search([("code", "=ilike", code)], limit=1)
            if not building and name:
                building = Building.search([("name", "=ilike", name)], limit=1)
            values = {
                key: cell(key)
                for key in ("street", "zip", "city", "section", "usage")
                if cell(key)
            }
            if name:
                values["name"] = name
            if code:
                values["code"] = code
            profile_name = cell("profile")
            if profile_name:
                profile = Profile.search([("name", "=ilike", profile_name)], limit=1)
                if profile:
                    values["profile_id"] = profile.id
                else:
                    warnings.append(_("Ligne %(line)s : profil « %(profile)s » inconnu.",
                                      line=line_number, profile=profile_name))
            if building:
                building.write(values)
                if building not in touched:
                    stats["buildings_upd"] += 1
            else:
                values.setdefault("name", code)
                building = Building.create(values)
                stats["buildings_new"] += 1
            touched |= building

            equipment_name, category_name = cell("equipment"), cell("category")
            if not (equipment_name or category_name):
                continue
            category = Category.browse()
            if category_name:
                category = Category.search([("name", "=ilike", category_name)], limit=1)
                if not category:
                    category = Category.create({"name": category_name})
                    stats["categories_new"] += 1
            equipment_name = equipment_name or category_name
            quantity = cell("quantity")
            equipment_values = {
                "name": equipment_name,
                "building_id": building.id,
                "category_id": category.id,
                "cm_quantity": int(float(quantity.replace(",", "."))) if quantity else 1,
            }
            if cell("reference"):
                equipment_values["serial_no"] = cell("reference")
            equipment = Equipment.search(
                [
                    ("building_id", "=", building.id),
                    ("name", "=ilike", equipment_name),
                    ("category_id", "=", category.id),
                ],
                limit=1,
            )
            if equipment:
                equipment.write(equipment_values)
                stats["equip_upd"] += 1
            else:
                Equipment.create(equipment_values)
                stats["equip_new"] += 1

        elements = self.env["cm.element"]
        if self.generate_elements:
            elements = touched.action_generate_elements()
        summary = [
            _("Bâtiments créés : %s", stats["buildings_new"]),
            _("Bâtiments mis à jour : %s", stats["buildings_upd"]),
            _("Équipements créés : %s", stats["equip_new"]),
            _("Équipements mis à jour : %s", stats["equip_upd"]),
            _("Catégories créées : %s", stats["categories_new"]),
            _("Contrôles créés : %s", len(elements)),
        ]
        self.write({"state": "done", "result": "\n".join(summary + warnings)})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_template(self):
        """Prépare un modèle Excel à remplir."""
        import openpyxl

        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = "Patrimoine"
        sheet.append(TEMPLATE_HEADERS)
        sheet.append(
            ["Maison communale", "MC", "Avenue de Mérode 75", "1330", "Rixensart", "Rixensart",
             "Administration", "Bâtiment administratif", "Extincteurs", "Extincteurs", 24, ""]
        )
        buffer = io.BytesIO()
        workbook.save(buffer)
        self.template_file = base64.b64encode(buffer.getvalue())
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/template_file/modele_patrimoine.xlsx?download=true",
            "target": "self",
        }

    def action_open_buildings(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "conformite_maintenance.cm_building_action"
        )
