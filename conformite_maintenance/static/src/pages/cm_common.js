/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

export const STATE_CLASS = {
    valid: "o_cm_valid",
    soon: "o_cm_soon",
    expired: "o_cm_expired",
    ko: "o_cm_ko",
    missing: "o_cm_missing",
    na: "o_cm_na",
    none: "o_cm_none",
};

export const LEGEND = [
    { cls: "o_cm_valid", label: "OK", text: "Valide" },
    { cls: "o_cm_soon", label: "J-30", text: "Expire ≤ 60 j" },
    { cls: "o_cm_expired", label: "Exp.", text: "Expirée" },
    { cls: "o_cm_ko", label: "NC", text: "Non conforme" },
    { cls: "o_cm_missing", label: "Manq.", text: "Manquante" },
    { cls: "o_cm_na", label: "n.a.", text: "Non applicable" },
];

/** Ouvre la fiche bâtiment (écran de la maquette). */
export function openBuildingSheet(action, id, name) {
    return action.doAction({
        type: "ir.actions.client",
        tag: "cm_building_sheet",
        name: name || "Bâtiment",
        context: { active_id: id },
    });
}

/** Fenêtre « Enregistrer une intervention » pour un contrôle, ou sans contrôle choisi. */
export async function openNewControl(orm, action, elementId, onClose) {
    let act;
    if (elementId) {
        act = await orm.call("cm.element", "action_new_control", [[elementId]]);
    } else {
        act = await orm.call("cm.control", "cm_action_new", []);
    }
    return action.doAction(act, { onClose });
}

export function openRecord(action, model, id, onClose) {
    return action.doAction(
        {
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "new",
        },
        { onClose }
    );
}

export function openList(action, model, name, domain, context) {
    return action.doAction({
        type: "ir.actions.act_window",
        name,
        res_model: model,
        domain: domain || [],
        context: context || {},
        views: [
            [false, "list"],
            [false, "form"],
        ],
    });
}
