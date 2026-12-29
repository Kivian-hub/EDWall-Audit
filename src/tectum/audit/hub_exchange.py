"""Automatic access to the Audit-owned register. No foreign database writes."""
import base64
import json
import os
from .hub_client import connect
from .document_links import editions


def start(workspace, args):
    peer = connect("Audit",workspace.project,workspace.scope)
    workspace.hub = peer
    if not peer:
        return
    sent = None
    def source():
        nonlocal sent
        with workspace.store.db() as db:
            version = db.execute("SELECT coalesce(max(sequence),0) FROM document_link_event").fetchone()[0]
            version=(version,db.execute("SELECT count(*) FROM document_edition").fetchone()[0])
            if version == sent:
                return None
            events, accepted = [], set()
            for raw, in db.execute("SELECT body FROM document_link_event ORDER BY sequence"):
                event = json.loads(raw)
                if event["module"] != "Audit" or event["id"].startswith("pdf:"):
                    continue
                if event["parent"] and event["parent"] not in accepted:
                    continue
                events.append(event)
                accepted.add(event["id"])
            entries=editions(db)
        peer.queue(dict(schema="edwall.document-links.v1", project=workspace.project, events=events,
                        **({"editions":entries} if entries else {})))
        sent = version

    # A pinned local publication always takes precedence. With no local pin, the
    # first Hub publication enables the scheduler and subsequent revisions stay separate.
    def refresh(client):
        if not args.pdf_folder or args.pdf_standard:
            return
        current = client.received("Standard")
        if not current:
            return
        import hashlib
        data = current["data"]
        raw = base64.b64decode(data["workbook"], validate=True)
        if hashlib.sha256(raw).hexdigest() != data["sha256"]:
            raise ValueError("Standard checksum changed")
        path = client.path.with_name("Standard.xlsx")
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != data["sha256"]:
            temporary = path.with_suffix(".part")
            temporary.write_bytes(raw)
            os.replace(temporary,path)
        if not getattr(workspace,"pdf_inbox",None):
            from .pdf_inbox import Inbox
            workspace.pdf_inbox = Inbox(workspace,args.pdf_folder,path,args.pdf_minutes,args.pdf_at)
            workspace.pdf_inbox.start()
    refresh(peer)
    peer.start(source,refresh)


def view(peer, since):
    result = dict(**peer.status(), sources={})
    for source in ("3D","Handover","Standard"):
        row = peer.received(source)
        if row:
            if row["version"] <= since:
                continue
            if source == "Standard":
                row["data"].pop("workbook",None)
            result["sources"][source] = row
    return result
