/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import { FileModel } from "@web/core/file_viewer/file_model";

/**
 * Fichier affichable par la visionneuse Odoo : pièce jointe Odoo ou document
 * Paperless servi par Odoo (/conformite/paperless/<id>/preview).
 */
export class CmPreviewFile extends FileModel {
    /** @type {number|false} */
    paperlessId = false;

    get urlRoute() {
        if (this.paperlessId) {
            return `/conformite/paperless/${this.paperlessId}/preview`;
        }
        return super.urlRoute;
    }

    get urlQueryParams() {
        return this.paperlessId ? {} : super.urlQueryParams;
    }

    get isPaperless() {
        return Boolean(this.paperlessId);
    }
}

/** Pièce jointe Odoo ({id, name, mimetype, checksum}). */
export function attachmentFile(values) {
    return Object.assign(new CmPreviewFile(), {
        id: values.id,
        name: values.name,
        mimetype: values.mimetype || "application/octet-stream",
        checksum: values.checksum,
        type: "binary",
    });
}

/** Document Paperless (rendu en PDF par Paperless). */
export function paperlessFile(paperlessId, name) {
    return Object.assign(new CmPreviewFile(), {
        id: `paperless-${paperlessId}`,
        paperlessId,
        name: name || `Paperless n° ${paperlessId}`,
        mimetype: "application/pdf",
        type: "binary",
    });
}
