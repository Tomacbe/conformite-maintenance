import base64
import io

import openpyxl

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CmCommon


@tagged("post_install", "-at_install")
class TestImport(CmCommon):
    def _wizard(self, content, filename):
        return self.env["cm.patrimoine.import"].create(
            {"file": base64.b64encode(content), "filename": filename}
        )

    def test_import_csv(self):
        csv_content = (
            "Bâtiment;Code bâtiment;Adresse;Code postal;Localité;Profil;Équipement;Catégorie;Quantité\n"
            "Salle polyvalente;SP;Rue X 2;1332;Genval;Test profil;Extincteurs;Test extincteurs;18\n"
            "Salle polyvalente;SP;;;;;Dévidoirs;Test dévidoirs;2\n"
            "Bâtiment test;BT;;;;;;;\n"
        ).encode("utf-8")
        wizard = self._wizard(csv_content, "patrimoine.csv")
        wizard.action_import()
        self.assertEqual(wizard.state, "done")
        hall = self.env["cm.building"].search([("code", "=", "SP")])
        self.assertEqual(hall.name, "Salle polyvalente")
        self.assertEqual(hall.city, "Genval")
        self.assertEqual(hall.profile_id, self.profile)
        self.assertEqual(len(hall.equipment_ids), 2)
        self.assertEqual(hall.equipment_ids.filtered(lambda e: e.name == "Extincteurs").cm_quantity, 18)
        self.assertTrue(self.env["maintenance.equipment.category"].search([("name", "=", "Test dévidoirs")]))
        # Éléments créés selon le profil : 2 du bâtiment + 1 pour les extincteurs
        self.assertEqual(len(hall.element_ids), 3)
        # Ré-import : mise à jour, pas de doublon
        self._wizard(csv_content, "patrimoine.csv").action_import()
        self.assertEqual(self.env["cm.building"].search_count([("code", "=", "SP")]), 1)
        self.assertEqual(len(hall.equipment_ids), 2)

    def test_import_xlsx(self):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Batiment", "Categorie", "Equipement", "Nombre"])
        sheet.append(["Crèche", "Test extincteurs", "Extincteurs", 4.0])
        buffer = io.BytesIO()
        workbook.save(buffer)
        self._wizard(buffer.getvalue(), "p.xlsx").action_import()
        creche = self.env["cm.building"].search([("name", "=", "Crèche")])
        self.assertEqual(creche.equipment_ids.cm_quantity, 4)

    def test_import_needs_building_column(self):
        wizard = self._wizard(b"Nom;Ville\nA;B\n", "x.csv")
        with self.assertRaises(UserError):
            wizard.action_import()

    def test_template(self):
        wizard = self.env["cm.patrimoine.import"].create({})
        action = wizard.action_template()
        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertTrue(wizard.template_file)
