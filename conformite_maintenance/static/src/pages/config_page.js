/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { openRecord } from "./cm_common";

export class ConfigPage extends Component {
    static template = "conformite_maintenance.ConfigPage";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({ data: null });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("cm.control.type", "cm_get_config", []);
    }

    open(model, id) {
        openRecord(this.action, model, id, () => this.load());
    }

    create(model) {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: model,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
    }

    async pushLists() {
        const message = await this.orm.call("cm.paperless", "cm_push_lists", []);
        this.notification.add(message, { title: "Listes envoyées à Paperless", type: "success", sticky: true });
    }

    async syncNow() {
        await this.orm.call("cm.paperless", "cm_sync_now", []);
        this.notification.add("Synchronisation terminée.", { type: "success" });
        this.load();
    }

    openAction(xmlid) {
        this.action.doAction(xmlid);
    }
}

registry.category("actions").add("cm_config_page", ConfigPage);
