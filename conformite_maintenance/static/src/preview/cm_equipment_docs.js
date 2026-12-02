/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { Component, onWillStart, onWillUpdateProps, status, useState } from "@odoo/owl";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { attachmentFile, paperlessFile } from "./cm_preview_file";

const TYPE_LABELS = {
    contract: "Contrat",
    datasheet: "Fiche technique",
    manual: "Mode d'emploi",
    certificate: "Certificat",
    other: "Autre",
};

/**
 * Modes d'emploi, fiches techniques et contrat d'un équipement :
 * un clic ouvre le document dans la visionneuse (même visionneuse que les preuves).
 *
 *   <widget name="cm_equipment_docs"/>
 */
export class CmEquipmentDocs extends Component {
    static template = "conformite_maintenance.CmEquipmentDocs";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.fileViewer = useFileViewer();
        this.state = useState({ items: [], loaded: false });
        onWillStart(() => this.load(this.props));
        onWillUpdateProps((next) => {
            if (next.record.resId !== this.props.record.resId) {
                return this.load(next);
            }
        });
    }

    async load(props = this.props) {
        if (status(this) === "destroyed") {
            return;
        }
        const equipmentId = props.record.resId;
        if (!equipmentId) {
            this.state.items = [];
            this.state.loaded = true;
            return;
        }
        const [docs, contracts] = await Promise.all([
            this.orm.searchRead(
                "cm.equipment.document",
                [["equipment_id", "=", equipmentId], ["doc_type", "!=", "contract"]],
                ["name", "doc_type", "file_name", "paperless_document_id"]
            ),
            this.orm.searchRead(
                "cm.contract",
                [["equipment_ids", "in", [equipmentId]]],
                ["name", "message_main_attachment_id", "paperless_document_id", "current_end"]
            ),
        ]);
        const attachments = docs.length
            ? await this.orm.searchRead(
                  "ir.attachment",
                  [
                      ["res_model", "=", "cm.equipment.document"],
                      ["res_field", "=", "file"],
                      ["res_id", "in", docs.map((d) => d.id)],
                  ],
                  ["name", "mimetype", "checksum", "res_id"]
              )
            : [];
        const contractAttIds = contracts
            .map((c) => c.message_main_attachment_id && c.message_main_attachment_id[0])
            .filter(Boolean);
        const contractAtts = contractAttIds.length
            ? await this.orm.read("ir.attachment", contractAttIds, ["name", "mimetype", "checksum"])
            : [];
        const attByDoc = Object.fromEntries(attachments.map((a) => [a.res_id, a]));
        const attById = Object.fromEntries(contractAtts.map((a) => [a.id, a]));
        const items = [];
        for (const doc of docs) {
            const att = attByDoc[doc.id];
            let file = att ? attachmentFile({ ...att, name: doc.file_name || att.name }) : null;
            if (!file && doc.paperless_document_id) {
                file = paperlessFile(doc.paperless_document_id, doc.name);
            }
            items.push({
                key: `doc-${doc.id}`,
                model: "cm.equipment.document",
                id: doc.id,
                name: doc.name,
                type: TYPE_LABELS[doc.doc_type] || "",
                typeKey: doc.doc_type,
                file,
            });
        }
        for (const contract of contracts) {
            const mainId = contract.message_main_attachment_id && contract.message_main_attachment_id[0];
            let file = attById[mainId] ? attachmentFile(attById[mainId]) : null;
            if (!file && contract.paperless_document_id) {
                file = paperlessFile(contract.paperless_document_id, contract.name);
            }
            items.push({
                key: `contract-${contract.id}`,
                model: "cm.contract",
                id: contract.id,
                name: contract.name,
                type: "Contrat",
                typeKey: "contract",
                file,
            });
        }
        if (status(this) === "destroyed") {
            return;
        }
        this.state.items = items;
        this.state.loaded = true;
    }

    get viewableFiles() {
        return this.state.items.map((item) => item.file).filter((file) => file && file.isViewable);
    }

    iconClass(item) {
        if (!item.file) {
            return "fa-file-o text-muted";
        }
        if (item.file.isPaperless) {
            return "fa-archive";
        }
        return item.file.isPdf ? "fa-file-pdf-o" : item.file.isImage ? "fa-file-image-o" : "fa-file-text-o";
    }

    /** Un clic : la visionneuse s'ouvre sur le document (flèches pour passer aux autres). */
    open(item) {
        if (item.file && item.file.isViewable) {
            this.fileViewer.open(item.file, this.viewableFiles);
        } else if (item.file) {
            window.open(item.file.downloadUrl, "_blank");
        } else {
            this.edit(item);
        }
    }

    edit(item) {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: item.typeKey === "contract" ? "Contrat" : "Mode d'emploi ou document",
                res_model: item.model,
                res_id: item.id,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
    }

    async add() {
        const { record } = this.props;
        if (!record.resId) {
            await record.save();
        }
        if (!record.resId) {
            return;
        }
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: "Nouveau document",
                res_model: "cm.equipment.document",
                views: [[false, "form"]],
                target: "new",
                context: { default_equipment_id: record.resId, default_doc_type: "manual" },
            },
            { onClose: () => this.load() }
        );
    }
}

registry.category("view_widgets").add("cm_equipment_docs", { component: CmEquipmentDocs });
