/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, status, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { openBuildingSheet, openRecord } from "./cm_common";

export class RemarkBoard extends Component {
    static template = "conformite_maintenance.RemarkBoard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, building: "", origin: "", dragId: null, overCol: null });
        onWillStart(() => this.load());
    }

    async load() {
        // Fenêtre fermée après avoir quitté l\'écran : rien à recharger.
        if (status(this) === "destroyed") {
            return;
        }
        this.state.data = await this.orm.call("cm.remark", "cm_get_board", [
            Number(this.state.building) || false,
            this.state.origin || false,
        ]);
    }

    setFilter(key, ev) {
        this.state[key] = ev.target.value;
        this.load();
    }

    openCard(card) {
        openRecord(this.action, "cm.remark", card.id, () => this.load());
    }

    openBuilding(card) {
        openBuildingSheet(this.action, card.building_id, card.building);
    }

    newRemark() {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "cm.remark",
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
    }

    // Glisser-déposer entre colonnes
    onDragStart(card, ev) {
        this.state.dragId = card.id;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", String(card.id));
    }

    onDragOver(column, ev) {
        ev.preventDefault();
        this.state.overCol = column.key;
    }

    onDragLeave(column) {
        if (this.state.overCol === column.key) {
            this.state.overCol = null;
        }
    }

    async onDrop(column, ev) {
        ev.preventDefault();
        const id = this.state.dragId || Number(ev.dataTransfer.getData("text/plain"));
        this.state.dragId = null;
        this.state.overCol = null;
        if (!id) {
            return;
        }
        const act = await this.orm.call("cm.remark", "cm_move", [[id], column.key]);
        if (act) {
            await this.action.doAction(act, { onClose: () => this.load() });
        } else {
            await this.load();
        }
    }
}

registry.category("actions").add("cm_remark_board", RemarkBoard);
