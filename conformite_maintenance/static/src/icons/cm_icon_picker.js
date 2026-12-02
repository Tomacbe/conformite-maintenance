/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onMounted, onWillStart, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { loadIconList, searchIcons } from "./cm_mdi";

/** Fenêtre de choix d'une icône (recherche en français ou en anglais). */
export class CmIconPicker extends Component {
    static template = "conformite_maintenance.CmIconPicker";
    static components = { Dialog };
    static props = {
        current: { type: String, optional: true },
        inherited: { type: String, optional: true },
        inheritedLabel: { type: String, optional: true },
        onSelect: Function,
        close: Function,
    };

    setup() {
        this.input = useRef("search");
        this.state = useState({ query: "", results: [] });
        this.list = [];
        onWillStart(async () => {
            this.list = await loadIconList();
            this.state.results = searchIcons(this.list, "");
        });
        onMounted(() => this.input.el?.focus());
    }

    onInput(ev) {
        this.state.query = ev.target.value;
        this.state.results = searchIcons(this.list, this.state.query);
    }

    pick(icon) {
        this.props.onSelect(icon);
        this.props.close();
    }

    reset() {
        this.props.onSelect(false);
        this.props.close();
    }
}
