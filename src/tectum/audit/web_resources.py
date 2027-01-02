"""Allowlisted Audit resources and workspace actions requiring session revalidation."""
from functools import cache
import json
from pathlib import Path

from . import assignments, personal_views, control_delivery, register_upload, inspection_route
from . import correction_route, supply_route, named_intake, epc_intake
from .positions import passport
from . import inspection_sources, epc_dispatch


RESOURCES = {"/": ("index.html", "text/html"), "/preview": ("preview.html", "text/html"),
          "/review": ("e16.html", "text/html"), "/review.js": ("e16.js", "text/javascript"),
          "/document-register.js": ("document-register.js", "text/javascript"),
          "/pdf-reader.js": ("pdf-reader.js", "text/javascript"),
          "/ocr-loader.js": ("ocr-loader.js", "text/javascript"),
          "/offline-ocr.js": ("offline-ocr.js", "text/javascript"),
          "/pdf-review.js": ("pdf-review.js", "text/javascript"),
          "/review_details.js": ("review_details.js", "text/javascript"),
          "/studio_review.js": ("studio_review.js", "text/javascript"),
          "/e16": ("e16.html", "text/html"), "/e16.js": ("e16.js", "text/javascript"),
          "/preview.html": ("preview.html", "text/html"),
          "/issues.js": ("issues.js", "text/javascript"),
          "/exchange.js": ("exchange.js", "text/javascript"),
          "/intake_choices.js": ("intake_choices.js", "text/javascript"),
          "/control_terms.js": ("control_terms.js", "text/javascript"),
          "/assignment_terms.js": ("assignment_terms.js", "text/javascript"),
          "/assigned.js": ("assigned.js", "text/javascript"), "/assigned_actions.js": ("assigned_actions.js", "text/javascript"),
          "/control_delivery.js": ("control_delivery.js", "text/javascript"),
          "/epc_dispatch.js": ("epc_dispatch.js", "text/javascript"),
          "/epc_intake.js": ("epc_intake.js", "text/javascript"),
          "/register_review.js": ("register_review.js", "text/javascript"),
          "/inspection_sources.js": ("inspection_sources.js", "text/javascript"),
    "/corrections.js": ("corrections.js", "text/javascript"),
    "/supply-delivery.js": ("supply_delivery.js", "text/javascript"),
    "/release-queue.js": ("release_queue.js", "text/javascript"),
    "/model-link.js": ("model_link.js", "text/javascript"),
    "/reference-desk.js": ("reference_desk.js", "text/javascript"),
          "/app.js": ("app.js", "text/javascript"),
          "/review_export.js": ("review_export.js", "text/javascript"),
          "/preview.js": ("preview.js", "text/javascript"),
          "/preview_fields.js": ("preview_fields.js", "text/javascript"),
          "/appearance.css": ("appearance.css", "text/css"),
          "/appearance.js": ("appearance.js", "text/javascript"),
          "/session_guard.js": ("session_guard.js", "text/javascript"),
          "/base.css": ("base.css", "text/css"), "/app.css": ("app.css", "text/css"),
          "/preview.css": ("preview.css", "text/css"),
          "/sources.js": ("sources.js", "text/javascript")}


# One deferred classic script prevents a partially loaded role workspace.
# Keep shared files available separately for the preview and review pages.
WORKSPACE_SCRIPTS = (
    "/appearance.js", "/session_guard.js", "/document-register.js", "/pdf-reader.js",
    "/ocr-loader.js", "/pdf-review.js", "/sources.js", "/issues.js",
    "/exchange.js", "/review_export.js", "/intake_choices.js", "/control_terms.js",
    "/assignment_terms.js", "/assigned_actions.js", "/control_delivery.js", "/epc_dispatch.js",
    "/epc_intake.js", "/register_review.js", "/inspection_sources.js", "/corrections.js",
    "/supply-delivery.js", "/release-queue.js", "/model-link.js", "/reference-desk.js",
    "/assigned.js", "/app.js",
)


@cache
def workspace_script():
    folder = Path(__file__).with_name("web_assets")
    parts = [(folder / RESOURCES[url][0]).read_bytes() for url in WORKSPACE_SCRIPTS]
    return b'"use strict";\n' + b"\n;\n".join(parts)


def views(workspace, account, body):
    if "link" in body:
        assignments.require(set(body)=={"action","link"} and body["action"] in {"open","export"})
        body["id"]=personal_views.parse_link(body.pop("link"),workspace.project)
    with workspace.store.db(write=body.get("action") not in ("list", "open", "export", "log")) as db:
        result = personal_views.execute(db, account, body)
        if body.get("action")=="list":
            assignments.present_links(db,account,result["sources"])
        if body.get("action") in ("open","export"):
            assignments.present_links(db,account,[result])
            result["link"]="EDWall/Audit/"+workspace.project+"/"+result["id"]
    return result


def position(workspace, account, body):
    assignments.require(set(body) == {"ref", "id"} and isinstance(body["ref"], str)
                        and isinstance(body["id"], str) and 0 < len(body["id"]) <= 160)
    with workspace.store.db() as db:
        candidate = next((row for row, fields in assignments.visible(db, account, "card", body["ref"])
                          if fields.get("position")), None)
        assignments.require(candidate)
        try:
            result = passport(workspace.sources._rows(db, candidate["delivery"]), workspace.project,
                              json.loads(candidate["area"]), body["id"])
        except (KeyError, ValueError):
            raise PermissionError("ACCESS_DENIED") from None
    return result


ASSIGNED_HANDLERS = {
    "/api/assigned/epc-dispatch": (epc_dispatch.dispatch, 200),
    "/api/assigned/saved-search": (assignments.search_preference, 200),
    "/api/assigned/inspection-source": (inspection_sources.resolve, 200),
    "/api/assigned/supply-delivery": (supply_route.dispatch, 200),
    "/api/assigned/revisions": (correction_route.dispatch, 200),
    "/api/assigned/register-review": (inspection_route.route, 200),
    "/api/assigned/epc-intake": (epc_intake.route, 200),
    "/api/assigned/register-upload": (register_upload.route, 200),
    "/api/assigned/control-delivery": (control_delivery.route, 200),
    "/api/assigned/intake": (named_intake.perform, 201),
    "/api/assigned/views": (views, 200),
    "/api/assigned/position": (position, 200),
}
