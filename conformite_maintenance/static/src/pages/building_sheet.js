/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, status, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { attachmentFile, paperlessFile } from "../preview/cm_preview_file";
import { STATE_CLASS, openList, openNewControl, openRecord } from "./cm_common";
import { HA_STATE_LABEL, haIconClass } from "../icons/cm_mdi";

const STATE_CHOICES = [
    { key: "auto", cls: "o_cm_none", label: "Auto", text: "Calculé (dernière intervention et périodicité)" },
    { key: "valid", cls: "o_cm_valid", label: "OK", text: "Valide" },
    { key: "soon", cls: "o_cm_soon", label: "J-", text: "Expire bientôt" },
    { key: "expired", cls: "o_cm_expired", label: "Exp.", text: "Expirée" },
    { key: "ko", cls: "o_cm_ko", label: "NC", text: "Non conforme" },
    { key: "missing", cls: "o_cm_missing", label: "Manq.", text: "Manquante" },
    { key: "na", cls: "o_cm_na", label: "n.a.", text: "Non applicable" },
];

export class BuildingSheet extends Component {
    static template = "conformite_maintenance.BuildingSheet";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.fileViewer = useFileViewer();
        this.stateClass = STATE_CLASS;
        this.haIconClass = haIconClass;
        this.haStateLabel = HA_STATE_LABEL;
        this.stateChoices = STATE_CHOICES;
        const context = this.props.action.context || {};
        this.buildingId = context.active_id || (this.props.action.params || {}).active_id;
        this.state = useState({ data: null, tab: "elements", menuFor: null, menuTop: 0, menuLeft: 0 });
        onWillStart(() => this.load());
    }

    async load() {
        // Fenêtre fermée après avoir quitté l\'écran : rien à recharger.
        if (status(this) === "destroyed") {
            return;
        }
        this.state.data = await this.orm.call("cm.building", "cm_get_sheet", [this.buildingId]);
    }

    get photoUrl() {
        const b = this.state.data;
        return b.has_image
            ? `/web/image/cm.building/${b.id}/image_512?unique=${encodeURIComponent(b.image_unique)}`
            : "/conformite_maintenance/static/src/img/building.svg";
    }

    setTab(tab) {
        this.state.tab = tab;
    }

    // Actions de l'en-tête
    async downloadFireFile() {
        const act = await this.orm.call("cm.building", "action_download_fire_file", [[this.buildingId]]);
        await this.action.doAction(act);
        this.load();
    }

    newControl(elementId) {
        openNewControl(this.orm, this.action, elementId, () => this.load());
    }

    editBuilding() {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "cm.building",
                res_id: this.buildingId,
                views: [[false, "form"]],
            },
            { onClose: () => this.load() }
        );
    }

    openHistory() {
        openList(this.action, "cm.control", "Historique des interventions", [
            ["building_id", "=", this.buildingId],
        ]);
    }

    openElement(row) {
        openRecord(this.action, "cm.element", row.id, () => this.load());
    }

    deleteElement(row) {
        this.dialog.add(ConfirmationDialog, {
            title: "Supprimer le contrôle",
            body:
                `Supprimer « ${row.name} » avec ses interventions et remarques ? ` +
                "À utiliser pour corriger une erreur. Si le contrôle ne s'applique pas à ce " +
                "bâtiment, préférez le statut « n.a. » (il reste justifié dans le dossier pompier).",
            confirmLabel: "Supprimer",
            confirm: async () => {
                await this.orm.unlink("cm.element", [row.id]);
                this.notification.add(`Contrôle « ${row.name} » supprimé.`, { type: "success" });
                await this.load();
            },
            cancel: () => {},
        });
    }

    previewPaperless(doc) {
        const file = paperlessFile(doc.paperless_id, doc.title);
        this.fileViewer.open(file, [file]);
    }

    openPaperless(doc) {
        openRecord(this.action, "cm.paperless.document", doc.id, () => this.load());
    }

    async ignorePaperless(doc) {
        await this.orm.call("cm.paperless.document", "action_ignore", [[doc.id]]);
        this.notification.add(`« ${doc.title} » ignoré (non avenu).`, { type: "info" });
        await this.load();
    }

    openRemark(remark) {
        openRecord(this.action, "cm.remark", remark.id, () => this.load());
    }

    openPlanned(item) {
        openRecord(this.action, "cm.control", item.id, () => this.load());
    }

    openEquipment(item) {
        openRecord(this.action, "maintenance.equipment", item.id, () => this.load());
    }

    newEquipment() {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "maintenance.equipment",
                views: [[false, "form"]],
                target: "new",
                context: { default_building_id: this.buildingId },
            },
            { onClose: () => this.load() }
        );
    }

    allRemarks() {
        openList(this.action, "cm.remark", "Remarques du bâtiment", [
            ["building_id", "=", this.buildingId],
        ]);
    }

    proofFile(proof) {
        return proof.paperless_id
            ? paperlessFile(proof.paperless_id, proof.name)
            : attachmentFile(proof);
    }

    proofUrl(row) {
        const file = this.proofFile(row.proof);
        return file.isPdf ? file.defaultSource.split("#")[0] : file.downloadUrl;
    }

    /** Aperçu de la preuve ; flèches pour passer aux preuves des autres contrôles. */
    openProof(row) {
        const files = [];
        let current = null;
        for (const other of this.state.data.rows) {
            if (!other.proof) {
                continue;
            }
            const file = this.proofFile(other.proof);
            if (!file.isViewable) {
                continue;
            }
            file.name = `${other.type} · ${other.proof.name}`;
            files.push(file);
            if (other.id === row.id) {
                current = file;
            }
        }
        if (current) {
            this.fileViewer.open(current, files);
        } else {
            window.open(this.proofUrl(row), "_blank");
        }
    }

    // Statut modifiable à la main
    toggleMenu(row, ev) {
        if (this.state.menuFor === row.id) {
            this.state.menuFor = null;
            return;
        }
        const rect = ev.currentTarget.getBoundingClientRect();
        const page = ev.currentTarget.closest(".o_cm_page");
        const pageRect = page.getBoundingClientRect();
        this.state.menuTop = rect.bottom - pageRect.top + page.scrollTop + 4;
        this.state.menuLeft = Math.max(8, rect.left - pageRect.left - 120);
        this.state.menuFor = row.id;
    }

    async setState(choice) {
        const id = this.state.menuFor;
        this.state.menuFor = null;
        let note = "";
        if (choice.key === "na") {
            note = window.prompt("Pourquoi ce contrôle ne s'applique-t-il pas ?", "") || "";
            if (!note.trim()) {
                this.notification.add("Une justification est demandée pour « non applicable ».", {
                    type: "warning",
                });
                return;
            }
        } else if (choice.key !== "auto") {
            note = window.prompt("Raison du changement de statut (facultatif)", "") || "";
        }
        await this.orm.call("cm.element", "cm_set_state", [[id], choice.key, note]);
        await this.load();
    }

    closeMenu() {
        this.state.menuFor = null;
    }
}

registry.category("actions").add("cm_building_sheet", BuildingSheet);
