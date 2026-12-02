/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, status, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { LEGEND, STATE_CLASS, openBuildingSheet, openList, openNewControl } from "./cm_common";

const STATE_FILTERS = {
    all: () => true,
    todo: (row) => ["expired", "ko", "missing"].includes(row.state),
    soon: (row) => row.state === "soon",
    compliant: (row) => row.rate === 100,
};

export class ConformityMatrix extends Component {
    static template = "conformite_maintenance.ConformityMatrix";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.legend = LEGEND;
        this.stateClass = STATE_CLASS;
        this.state = useState({
            data: null,
            search: "",
            section: "",
            filter: "all",
            typeId: "",
            hiddenTypes: [],
            compact: false,
            showColumns: false,
        });
        onWillStart(() => this.load(true));
    }

    async load(applyPrefs = false) {
        // Fenêtre fermée après avoir quitté l\'écran : rien à recharger.
        if (status(this) === "destroyed") {
            return;
        }
        this.state.data = await this.orm.call("cm.building", "cm_get_matrix", []);
        if (applyPrefs) {
            const prefs = this.state.data.prefs || {};
            this.state.hiddenTypes = prefs.hidden_types || [];
            this.state.section = prefs.section || "";
            this.state.filter = prefs.filter || "all";
            this.state.compact = Boolean(prefs.compact);
        }
    }

    // Vue personnalisée : colonnes affichées, filtres et mode compact, mémorisés par utilisateur
    savePrefs() {
        const { hiddenTypes, section, filter, compact } = this.state;
        this.orm.call("cm.building", "cm_save_matrix_prefs", [
            { hidden_types: hiddenTypes, section, filter, compact },
        ]);
    }

    isHidden(type) {
        return this.state.hiddenTypes.includes(type.id);
    }

    toggleType(type) {
        const hidden = new Set(this.state.hiddenTypes);
        hidden.has(type.id) ? hidden.delete(type.id) : hidden.add(type.id);
        this.state.hiddenTypes = [...hidden];
        this.savePrefs();
    }

    showAllTypes(show) {
        this.state.hiddenTypes = show ? [] : this.state.data.types.map((t) => t.id);
        this.savePrefs();
    }

    toggleCompact() {
        this.state.compact = !this.state.compact;
        this.savePrefs();
    }

    toggleColumns() {
        this.state.showColumns = !this.state.showColumns;
    }

    resetView() {
        Object.assign(this.state, {
            hiddenTypes: [],
            section: "",
            filter: "all",
            typeId: "",
            search: "",
            compact: false,
        });
        this.savePrefs();
    }

    get types() {
        const typeId = Number(this.state.typeId);
        const hidden = new Set(this.state.hiddenTypes);
        return this.state.data.types.filter(
            (t) => (!typeId || t.id === typeId) && (typeId || !hidden.has(t.id))
        );
    }

    get rows() {
        const { data, search, section, filter } = this.state;
        const term = search.trim().toLowerCase();
        const keep = STATE_FILTERS[filter];
        const typeIds = new Set(this.types.map((t) => t.id));
        return data.rows
            .filter(
                (row) =>
                    keep(row) &&
                    (!section || row.section === section) &&
                    (!term ||
                        row.name.toLowerCase().includes(term) ||
                        (row.address || "").toLowerCase().includes(term))
            )
            .map((row) => ({ ...row, shown: row.cells.filter((c) => typeIds.has(c.type_id)) }));
    }

    get tiles() {
        const { data } = this.state;
        const t = data.totals;
        return [
            { label: "Bâtiments suivis", value: data.building_count, cls: "" },
            { label: "Entièrement conformes", value: data.compliant_count, cls: "o_cm_t_valid" },
            { label: "Expirent dans 60 jours", value: t.soon, cls: "o_cm_t_soon" },
            { label: "Preuves expirées", value: t.expired + t.ko, cls: "o_cm_t_expired" },
            { label: "Preuves manquantes", value: t.missing, cls: "o_cm_t_missing" },
            { label: "Remarques ouvertes", value: data.open_remarks, cls: "o_cm_t_remarks" },
        ];
    }

    setField(key, ev) {
        this.state[key] = ev.target.value;
        if (key === "section" || key === "filter") {
            this.savePrefs();
        }
    }

    openBuilding(row) {
        openBuildingSheet(this.action, row.id, row.name);
    }

    openCell(row, cell) {
        if (cell.state === "none") {
            return;
        }
        openList(this.action, "cm.element", row.name, [
            ["building_id", "=", row.id],
            ["control_type_id", "=", cell.type_id],
        ]);
    }

    newControl() {
        openNewControl(this.orm, this.action, false, () => this.load());
    }

    openDue(item) {
        openBuildingSheet(this.action, item.building_id, item.building);
    }

    openProposed(item) {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "cm.control",
                res_id: item.id,
                views: [[false, "form"]],
            },
            { onClose: () => this.load() }
        );
    }

    openAllProposed() {
        this.action.doAction("conformite_maintenance.cm_control_action_proposed");
    }

    exportTable() {
        openList(this.action, "cm.element", "Contrôles", [], {
            group_by: ["building_id"],
        });
    }
}

registry.category("actions").add("cm_conformity_matrix", ConformityMatrix);
