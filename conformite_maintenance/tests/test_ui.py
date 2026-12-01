from odoo.tests import HttpCase, tagged

WAIT = """
    const wait = async (selector) => {
        for (let i = 0; i < 100; i++) {
            const node = document.querySelector(selector);
            if (node) { return node; }
            await new Promise((resolve) => setTimeout(resolve, 100));
        }
        throw new Error('Introuvable : ' + selector);
    };
"""


@tagged("post_install", "-at_install")
class TestUi(HttpCase):
    def test_pages_load(self):
        building = self.env["cm.building"].create({"name": "Bâtiment navigateur"})
        self.env["cm.remark"].create(
            {"name": "Remarque navigateur", "element_id": building.element_ids[0].id}
        )
        # Tableau de conformité, puis fiche bâtiment par un clic
        self.browser_js(
            "/odoo/action-conformite_maintenance.cm_matrix_action",
            WAIT + """
            (async () => {
                const link = [...document.querySelectorAll('.o_cm_matrix_tbl tbody a')]
                    .find((a) => a.textContent.includes('Bâtiment navigateur'));
                link.click();
                await wait('.o_cm_sheet_head');
                if (!document.querySelector('.o_cm_sheet_head').textContent.includes('Bâtiment navigateur')) {
                    throw new Error('Fiche bâtiment incorrecte');
                }
                document.querySelector('.o_cm_tbl tbody .o_cm_badge').click();
                await wait('.o_cm_state_menu');
                console.log('test successful');
            })().catch((e) => console.error(e.message));
            """,
            ready="!!document.querySelector('.o_cm_matrix_tbl')",
            login="admin",
        )
        for action, selector in (
            ("cm_patrimoine_page_action", ".o_cm_page h1"),
            ("cm_remark_board_action", ".o_cm_rcard"),
            ("cm_config_page_action", ".o_cm_page .o_cm_tbl"),
        ):
            self.browser_js(
                f"/odoo/action-conformite_maintenance.{action}",
                "console.log('test successful')",
                ready=f"!!document.querySelector('{selector}')",
                login="admin",
            )

    def test_prestation_dialog(self):
        self.env["cm.building"].create({"name": "Bâtiment dialogue"})
        self.browser_js(
            "/odoo/action-conformite_maintenance.cm_matrix_action",
            WAIT + """
            (async () => {
                [...document.querySelectorAll('button.o_cm_btn')]
                    .find((b) => b.textContent.includes('Enregistrer une intervention')).click();
                await wait('.modal .o_cm_prestation');
                await wait('.modal .o_cm_segmented');
                console.log('test successful');
            })().catch((e) => console.error(e.message));
            """,
            ready="!!document.querySelector('.o_cm_matrix_tbl')",
            login="admin",
        )

    def test_maintenance_screens(self):
        """Volet Maintenance : fiche équipement, dépannage, contrat, budget, lignes s'affichent."""
        building = self.env["cm.building"].create({"name": "Bâtiment maintenance"})
        category = self.env["maintenance.equipment.category"].create(
            {"name": "Intrusion navigateur", "cm_requires_line": True}
        )
        equipment = self.env["maintenance.equipment"].create(
            {"name": "Centrale navigateur", "building_id": building.id, "category_id": category.id,
             "cm_memo": "<p>Code 1234</p>"}
        )
        article = self.env["account.analytic.account"].create({
            "name": "Installations de sécurité", "code": "137/125-06",
            "plan_id": self.env.ref("conformite_maintenance.cm_budget_plan").id,
        })
        contract = self.env["cm.contract"].create({
            "name": "Contrat navigateur", "equipment_ids": [(6, 0, equipment.ids)],
            "amount_annual": 1200, "analytic_distribution": {str(article.id): 100},
        })
        repair = self.env["maintenance.request"].create({
            "name": "Dépannage navigateur", "maintenance_type": "corrective",
            "equipment_id": equipment.id,
            "cm_line_ids": [(0, 0, {"name": "Batterie", "price_unit": 95})],
            "analytic_distribution": {str(article.id): 100},
        })
        self.env["cm.budget.line"].create({"account_id": article.id, "amount_initial": 5000})
        line = self.env["cm.phone.line"].create({"name": "0470 00 00 01", "building_id": building.id})
        equipment.cm_phone_line_id = line
        for url, selector in (
            (f"/odoo/action-conformite_maintenance.cm_equipment_action/{equipment.id}", ".o_cm_side_card"),
            (f"/odoo/action-conformite_maintenance.cm_repair_action/{repair.id}", ".o_field_analytic_distribution"),
            (f"/odoo/action-conformite_maintenance.cm_contract_action/{contract.id}", ".o_cm_dropzone"),
            ("/odoo/action-conformite_maintenance.cm_budget_line_action", ".o_data_row"),
            ("/odoo/action-conformite_maintenance.cm_phone_line_action", ".o_data_row"),
            ("/odoo/action-conformite_maintenance.cm_equipment_missing_line_action", ".o_view_nocontent, .o_data_row"),
        ):
            self.browser_js(url, "console.log('test successful')",
                            ready=f"!!document.querySelector('{selector}')", login="admin")
