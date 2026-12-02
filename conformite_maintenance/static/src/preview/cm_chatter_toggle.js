/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/**
 * Bouton « Discussion » : replie / déplie la discussion (chatter) de la fiche.
 * Repliée par défaut ; le choix est mémorisé par modèle dans ce navigateur.
 *
 *   <widget name="cm_chatter_toggle"/>
 */
export class CmChatterToggle extends Component {
    static template = "conformite_maintenance.CmChatterToggle";
    static props = { ...standardWidgetProps };

    setup() {
        this.root = useRef("root");
        this.storageKey = `cm_chatter_open:${this.props.record.resModel}`;
        let open = false;
        try {
            open = browser.localStorage.getItem(this.storageKey) === "1";
        } catch {
            open = false;
        }
        this.state = useState({ open });
        useEffect(
            (el, isOpen) => {
                const renderer = el && el.closest(".o_form_renderer");
                if (!renderer) {
                    return;
                }
                renderer.classList.toggle("o_cm_chatter_closed", !isOpen);
                return () => renderer.classList.remove("o_cm_chatter_closed");
            },
            () => [this.root.el, this.state.open]
        );
    }

    toggle() {
        this.state.open = !this.state.open;
        try {
            browser.localStorage.setItem(this.storageKey, this.state.open ? "1" : "0");
        } catch {
            // Stockage du navigateur indisponible : le choix vaut pour cette fiche.
        }
    }
}

registry.category("view_widgets").add("cm_chatter_toggle", { component: CmChatterToggle });
