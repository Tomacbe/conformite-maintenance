/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, status, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { STATE_CLASS, openBuildingSheet, openList, openRecord } from "./cm_common";
import { HA_STATE_LABEL, haIconClass } from "../icons/cm_mdi";

export class Patrimoine extends Component {
    static template = "conformite_maintenance.Patrimoine";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.stateClass = STATE_CLASS;
        this.haIconClass = haIconClass;
        this.haStateLabel = HA_STATE_LABEL;
        this.state = useState({ data: null, view: "equipments", search: "" });
        onWillStart(() => this.load());
    }

    async load() {
        // Fenêtre fermée après avoir quitté l\'écran : rien à recharger.
        if (status(this) === "destroyed") {
            return;
        }
        this.state.data = await this.orm.call("cm.building", "cm_get_patrimoine", []);
    }

    setView(view) {
        this.state.view = view;
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
    }

    match(...texts) {
        const term = this.state.search.trim().toLowerCase();
        return !term || texts.some((text) => (text || "").toLowerCase().includes(term));
    }

    get groups() {
        return this.state.data.groups
            .map((group) => ({
                ...group,
                shown: group.items.filter((item) => this.match(item.name, item.building, group.title)),
            }))
            .filter((group) => group.shown.length);
    }

    get buildings() {
        return this.state.data.buildings.filter((b) => this.match(b.name, b.address, b.profile));
    }

    generate() {
        this.action.doAction("conformite_maintenance.cm_patrimoine_import_action", {
            onClose: () => this.load(),
        });
    }

    newBuilding() {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "cm.building",
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
    }

    openBuilding(id, name) {
        openBuildingSheet(this.action, id, name);
    }

    openEquipment(item) {
        openRecord(this.action, "maintenance.equipment", item.id, () => this.load());
    }

    openOrphans() {
        openList(this.action, "maintenance.equipment", "Équipements sans contrôle", [
            ["building_id", "!=", false],
            ["cm_element_ids", "=", false],
        ]);
    }
}

registry.category("actions").add("cm_patrimoine", Patrimoine);
