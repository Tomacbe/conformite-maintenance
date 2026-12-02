/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, onWillUpdateProps, status, useState } from "@odoo/owl";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { attachmentFile, paperlessFile } from "./cm_preview_file";

function m2oId(value) {
    if (!value) {
        return false;
    }
    if (Array.isArray(value)) {
        return value[0];
    }
    return value.id || false;
}

/**
 * Aperçu des pièces jointes directement dans la fiche (sans dépendre de la
 * largeur d'écran ni du chatter) : PDF et images, plus le document Paperless.
 *
 *   <widget name="cm_attachment_preview" paperless_field="paperless_document_id"/>
 */
export class CmAttachmentPreview extends Component {
    static template = "conformite_maintenance.CmAttachmentPreview";
    static props = {
        ...standardWidgetProps,
        paperlessField: { type: String, optional: true },
        paperlessName: { type: String, optional: true },
        relatedField: { type: String, optional: true },
        binaryField: { type: String, optional: true },
        filenameField: { type: String, optional: true },
        height: { type: String, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.fileViewer = useFileViewer();
        this.state = useState({ files: [], index: 0, loaded: false });
        this.key = null;
        onWillStart(() => this.load(this.props));
        onWillUpdateProps((next) => {
            if (this.computeKey(next) !== this.key) {
                return this.load(next);
            }
        });
    }

    relatedRecords(props) {
        const list = props.relatedField && props.record.data[props.relatedField];
        return list && list.records ? list.records : [];
    }

    computeKey(props) {
        const data = props.record.data;
        if (props.relatedField) {
            return JSON.stringify(
                this.relatedRecords(props).map((rec) => [
                    rec.resId,
                    m2oId(rec.data.message_main_attachment_id),
                    rec.data.paperless_document_id || false,
                ])
            );
        }
        return JSON.stringify([
            props.record.resModel,
            props.record.resId,
            m2oId(data.message_main_attachment_id),
            data.message_attachment_count,
            props.paperlessField ? data[props.paperlessField] : false,
            props.binaryField ? data[props.binaryField] : false,
        ]);
    }

    /** Une preuve par enregistrement lié (ex. interventions d'un contrôle), la plus récente d'abord. */
    async loadRelated(props) {
        const records = [...this.relatedRecords(props)].sort((a, b) => {
            const da = a.data.date ? a.data.date.toMillis() : 0;
            const db = b.data.date ? b.data.date.toMillis() : 0;
            return db - da;
        });
        const attachmentIds = records
            .map((rec) => m2oId(rec.data.message_main_attachment_id))
            .filter(Boolean);
        const attachments = attachmentIds.length
            ? await this.orm.read("ir.attachment", attachmentIds, ["name", "mimetype", "checksum"])
            : [];
        const byId = Object.fromEntries(attachments.map((a) => [a.id, a]));
        const files = [];
        for (const rec of records) {
            const label = rec.data.date ? rec.data.date.toFormat("dd/MM/yyyy") : "";
            const attachment = byId[m2oId(rec.data.message_main_attachment_id)];
            let file = null;
            if (attachment) {
                file = attachmentFile(attachment);
            } else if (rec.data.paperless_document_id) {
                file = paperlessFile(rec.data.paperless_document_id);
            }
            if (file && file.isViewable) {
                file.name = label ? `${label} · ${file.name}` : file.name;
                files.push(file);
            }
        }
        return files;
    }

    async load(props) {
        if (status(this) === "destroyed") {
            return;
        }
        this.key = this.computeKey(props);
        if (props.relatedField) {
            this.state.files = await this.loadRelated(props);
            this.state.index = 0;
            this.state.loaded = true;
            return;
        }
        const { record } = props;
        const files = [];
        if (record.resId) {
            const attachments = await this.orm.searchRead(
                "ir.attachment",
                [
                    ["res_model", "=", record.resModel],
                    ["res_id", "=", record.resId],
                    // Champ fichier (ex. pièce jointe d'un mode d'emploi) ou pièces de la discussion
                    ["res_field", "=", props.binaryField || false],
                ],
                ["name", "mimetype", "checksum"],
                { order: "id desc" }
            );
            const mainId = m2oId(record.data.message_main_attachment_id);
            attachments.sort((a, b) => (b.id === mainId) - (a.id === mainId));
            // Une pièce jointe de champ fichier porte le nom du champ : on affiche le vrai nom.
            const fileName = props.filenameField && record.data[props.filenameField];
            for (const attachment of attachments) {
                const file = attachmentFile(
                    fileName && props.binaryField ? { ...attachment, name: fileName } : attachment
                );
                if (file.isViewable) {
                    files.push(file);
                }
            }
        }
        const paperlessId = props.paperlessField && record.data[props.paperlessField];
        if (paperlessId && !files.length) {
            files.push(paperlessFile(paperlessId, props.paperlessName));
        }
        this.state.files = files;
        this.state.index = Math.min(this.state.index, Math.max(files.length - 1, 0));
        this.state.loaded = true;
    }

    get current() {
        return this.state.files[this.state.index];
    }

    get height() {
        return this.props.height || "75vh";
    }

    select(index) {
        this.state.index = index;
    }

    openViewer() {
        this.fileViewer.open(this.current, this.state.files);
    }

    get openUrl() {
        const file = this.current;
        return file.isPdf ? file.defaultSource.split("#")[0] : file.defaultSource;
    }
}

export const cmAttachmentPreview = {
    component: CmAttachmentPreview,
    extractProps: ({ attrs }) => ({
        paperlessField: attrs.paperless_field,
        paperlessName: attrs.paperless_name,
        height: attrs.height,
        relatedField: attrs.related_field,
        binaryField: attrs.binary_field,
        filenameField: attrs.filename_field,
    }),
};

registry.category("view_widgets").add("cm_attachment_preview", cmAttachmentPreview);
