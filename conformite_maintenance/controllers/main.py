# Copyright 2026 Commune de Rixensart
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import hmac
import json
import logging

from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)


class PaperlessWebhook(http.Controller):
    """Reçoit l'appel d'un workflow Paperless-ngx (action « Webhook »)."""

    @http.route(
        "/conformite/paperless/webhook",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def paperless_webhook(self, **params):
        config = request.env["ir.config_parameter"].sudo()
        secret = config.get_param("conformite_maintenance.paperless_webhook_secret") or ""
        given = request.httprequest.headers.get("X-Cm-Secret") or params.get("secret") or ""
        if not secret or not hmac.compare_digest(secret, given):
            return request.make_json_response({"status": "forbidden"}, status=403)

        payload = dict(params)
        payload.pop("secret", None)
        body = request.httprequest.get_data(as_text=True)
        if body:
            try:
                data = json.loads(body)
                if isinstance(data, dict):
                    payload.update(data)
            except ValueError:
                pass
        record = request.env["cm.paperless"].sudo()._cm_handle_webhook(payload)
        if not record:
            return request.make_json_response({"status": "ignored"}, status=400)
        return request.make_json_response({"status": "ok", "document": record.paperless_id})


class PaperlessPreview(http.Controller):
    """Sert dans Odoo l'aperçu et la vignette d'un document Paperless.

    Le jeton Paperless reste côté serveur ; seuls les documents connus de l'app
    (rattachés à un contrôle, ou listés dans « Documents Paperless ») sont servis.
    """

    def _cm_allowed(self, paperless_id):
        env = request.env
        user = env.user
        if not user.has_group("conformite_maintenance.group_cm_user"):
            return False
        if env["cm.control"].search_count([("paperless_document_id", "=", paperless_id)], limit=1):
            return True
        return bool(
            user.has_group("conformite_maintenance.group_cm_agent")
            and env["cm.paperless.document"].search_count(
                [("paperless_id", "=", paperless_id)], limit=1
            )
        )

    def _cm_serve(self, paperless_id, kind, max_age, download=False):
        if not self._cm_allowed(paperless_id):
            raise request.not_found()
        service = request.env["cm.paperless"].sudo()
        if not service._cm_enabled():
            raise request.not_found()
        try:
            response = service._cm_request("GET", f"/api/documents/{paperless_id}/{kind}/")
        except UserError as error:
            _logger.info("Aperçu Paperless %s indisponible : %s", paperless_id, error)
            raise request.not_found() from error
        content_type = response.headers.get("Content-Type") or "application/octet-stream"
        disposition = "attachment" if download else "inline"
        extension = ".pdf" if "pdf" in content_type else ""
        return request.make_response(
            response.content,
            headers=[
                ("Content-Type", content_type),
                ("Content-Disposition", f'{disposition}; filename="paperless-{paperless_id}{extension}"'),
                ("Cache-Control", f"private, max-age={max_age}"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )

    @http.route(
        "/conformite/paperless/<int:paperless_id>/preview",
        type="http",
        auth="user",
        methods=["GET"],
        readonly=True,
    )
    def paperless_preview(self, paperless_id, **kwargs):
        if kwargs.get("download"):
            return self._cm_serve(paperless_id, "download", 0, download=True)
        return self._cm_serve(paperless_id, "preview", 300)

    @http.route(
        "/conformite/paperless/<int:paperless_id>/thumb",
        type="http",
        auth="user",
        methods=["GET"],
        readonly=True,
    )
    def paperless_thumb(self, paperless_id, **kwargs):
        return self._cm_serve(paperless_id, "thumb", 86400)
