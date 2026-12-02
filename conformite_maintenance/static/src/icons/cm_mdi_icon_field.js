/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { CmIconPicker } from "./cm_icon_picker";
import { HA_STATE_LABEL, haIconClass } from "./cm_mdi";

/**
 * Icône ronde façon Home Assistant, colorée selon l'état de conformité.
 *
 *   <field name="cm_icon" widget="cm_mdi_icon" options="{'state_field': 'cm_state', 'size': 'lg'}"/>
 *
 * Modifiable (champ non en lecture seule) : un clic ouvre le choix d'icône.
 * « fallback_field » : icône affichée quand le champ est vide (ex. celle de la catégorie).
 */
export class CmMdiIconField extends Component {
    static template = "conformite_maintenance.CmMdiIconField";
    static props = {
        ...standardFieldProps,
        stateField: { type: String, optional: true },
        fallbackField: { type: String, optional: true },
        size: { type: String, optional: true },
    };

    setup() {
        this.dialog = useService("dialog");
    }

    get data() {
        return this.props.record.data;
    }

    get value() {
        return this.data[this.props.name] || "";
    }

    get inherited() {
        return (this.props.fallbackField && this.data[this.props.fallbackField]) || "";
    }

    get icon() {
        return this.value || this.inherited || "tools";
    }

    get stateKey() {
        return this.props.stateField ? this.data[this.props.stateField] : false;
    }

    get iconClass() {
        return haIconClass(this.icon, this.stateKey, this.props.size || "md");
    }

    get title() {
        const label = this.stateKey ? HA_STATE_LABEL[this.stateKey] || "" : "";
        if (!this.props.readonly) {
            return label ? `${label} · cliquer pour changer l'icône` : "Cliquer pour changer l'icône";
        }
        return label;
    }

    openPicker() {
        if (this.props.readonly) {
            return;
        }
        this.dialog.add(CmIconPicker, {
            current: this.value,
            inherited: this.props.fallbackField ? this.categoryIcon : "",
            inheritedLabel: "Reprendre l'icône de la catégorie",
            onSelect: (icon) => this.props.record.update({ [this.props.name]: icon || false }),
        });
    }

    /** Icône de la catégorie (si le champ de repli suit l'exception, on ne l'affiche pas). */
    get categoryIcon() {
        return this.inherited && this.inherited !== this.value ? this.inherited : "";
    }
}

export const cmMdiIconField = {
    component: CmMdiIconField,
    displayName: "Icône (Home Assistant)",
    supportedTypes: ["char"],
    extractProps: ({ options }) => ({
        stateField: options.state_field,
        fallbackField: options.fallback_field,
        size: options.size,
    }),
};

registry.category("fields").add("cm_mdi_icon", cmMdiIconField);
