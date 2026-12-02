/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { status, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { checkFileSize } from "@web/core/utils/files";
import { getDataURLFromFile } from "@web/core/utils/urls";
import { BinaryField, binaryField } from "@web/views/fields/binary/binary_field";

/**
 * Champ fichier avec glisser-déposer : on dépose le fichier sur la zone
 * (toute la zone « .o_cm_dropzone » qui entoure le champ) ou on clique pour parcourir.
 * Sur une fiche déjà enregistrée, le fichier est enregistré aussitôt (il apparaît
 * dans l'aperçu) ; dans une fenêtre de création, il part avec « Enregistrer ».
 *
 *   <field name="report_upload" filename="report_upload_name" widget="cm_dropzone"/>
 */
export class CmDropzoneField extends BinaryField {
    static template = "conformite_maintenance.CmDropzoneField";

    setup() {
        super.setup();
        this.root = useRef("root");
        this.dropState = useState({ over: false, busy: false });
        let depth = 0;
        const hasFiles = (ev) => [...(ev.dataTransfer?.types || [])].includes("Files");
        const onEnter = (ev) => {
            if (!hasFiles(ev) || this.props.readonly) {
                return;
            }
            ev.preventDefault();
            depth++;
            this.dropState.over = true;
        };
        const onOver = (ev) => {
            if (!hasFiles(ev) || this.props.readonly) {
                return;
            }
            ev.preventDefault();
            ev.dataTransfer.dropEffect = "copy";
        };
        const onLeave = () => {
            depth = Math.max(depth - 1, 0);
            if (!depth) {
                this.dropState.over = false;
            }
        };
        const onDrop = (ev) => {
            if (!hasFiles(ev) || this.props.readonly) {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();
            depth = 0;
            this.dropState.over = false;
            const file = ev.dataTransfer.files[0];
            if (file) {
                this.onDroppedFile(file);
            }
        };
        useEffect(
            (el) => {
                if (!el) {
                    return;
                }
                const zone = el.closest(".o_cm_dropzone") || el;
                zone.classList.add("o_cm_drop_target");
                zone.addEventListener("dragenter", onEnter);
                zone.addEventListener("dragover", onOver);
                zone.addEventListener("dragleave", onLeave);
                zone.addEventListener("drop", onDrop);
                return () => {
                    zone.removeEventListener("dragenter", onEnter);
                    zone.removeEventListener("dragover", onOver);
                    zone.removeEventListener("dragleave", onLeave);
                    zone.removeEventListener("drop", onDrop);
                };
            },
            () => [this.root.el]
        );
        useEffect(
            (over, el) => {
                const zone = el && (el.closest(".o_cm_dropzone") || el);
                zone?.classList.toggle("o_cm_drag_over", over);
            },
            () => [this.dropState.over, this.root.el]
        );
    }

    async onDroppedFile(file) {
        if (!checkFileSize(file.size, this.notification)) {
            return;
        }
        this.dropState.busy = true;
        try {
            const dataUrl = await getDataURLFromFile(file);
            if (status(this) === "destroyed") {
                return;
            }
            await this.update({ name: file.name, data: dataUrl.split(",")[1] });
        } finally {
            if (status(this) !== "destroyed") {
                this.dropState.busy = false;
            }
        }
    }

    async update(values) {
        await super.update(values);
        const { record } = this.props;
        // Fiche existante : on enregistre tout de suite pour que la pièce jointe
        // soit créée et s'affiche dans l'aperçu.
        if (values.data && record.resId && status(this) !== "destroyed") {
            await record.save();
        }
    }
}

export const cmDropzoneField = {
    ...binaryField,
    component: CmDropzoneField,
    displayName: "Fichier (glisser-déposer)",
};

registry.category("fields").add("cm_dropzone", cmDropzoneField);
