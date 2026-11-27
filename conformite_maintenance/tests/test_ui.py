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
                    .find((b) => b.textContent.includes('Enregistrer une prestation')).click();
                await wait('.modal .o_cm_prestation');
                await wait('.modal .o_cm_segmented');
                console.log('test successful');
            })().catch((e) => console.error(e.message));
            """,
            ready="!!document.querySelector('.o_cm_matrix_tbl')",
            login="admin",
        )
