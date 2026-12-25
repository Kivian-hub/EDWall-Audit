"""Operator CLI for AU-5 JSON extraction templates and registered originals.

Usage examples (from Audit with src on PYTHONPATH, or from Audit/src):

  python -m tectum.audit.template_cli --db templates.sqlite3 \
      register template.json --actor operator
  python -m tectum.audit.template_cli --db templates.sqlite3 versions equipment-power
  python -m tectum.audit.template_cli --db templates.sqlite3 \
      extract --registry audit.sqlite3 --delivery 1 --source wire-delivery-json \
      --template equipment-power --version 1.1.0
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

from .sources import SourceRegistry
from .templates import TemplateError, TemplateRegistry, extract_registered_original


def _encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="TemplateRegistry SQLite database")
    parser.add_argument("--project", help="limit templates to project (requires --scope)")
    parser.add_argument("--scope", help="limit templates to scope (requires --project)")
    commands = parser.add_subparsers(dest="command", required=True)

    register = commands.add_parser("register", help="register an immutable template version")
    register.add_argument("template", type=Path)
    register.add_argument("--actor", required=True)

    get = commands.add_parser("get", help="show one stored template version")
    get.add_argument("template_id")
    get.add_argument("version")

    versions = commands.add_parser("versions", help="list stored versions for one template id")
    versions.add_argument("template_id")

    extract = commands.add_parser("extract", help="extract fields from a registered original")
    extract.add_argument("--registry", type=Path, required=True, help="SourceRegistry SQLite database")
    extract.add_argument("--delivery", type=int, required=True)
    extract.add_argument("--source", required=True)
    extract.add_argument("--template", required=True)
    extract.add_argument("--version", required=True)
    return parser


def _read_template(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TemplateError("INVALID_TEMPLATE_FILE", str(path), str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        templates = TemplateRegistry(args.db, args.project, args.scope)
        if args.command == "register":
            result = templates.register(_read_template(args.template), actor=args.actor)
        elif args.command == "get":
            result = templates.get(args.template_id, args.version)
        elif args.command == "versions":
            result = templates.versions(args.template_id)
        else:
            stored = templates.get(args.template, args.version)
            sources = SourceRegistry(args.registry)
            if args.project is not None and not sources.within_scope(
                    args.delivery, args.project, args.scope):
                raise TemplateError("DELIVERY_NOT_FOUND", str(args.delivery),
                                    "delivery is outside the template project/scope")
            result = extract_registered_original(sources, args.delivery, args.source, stored["template"])
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(_encode(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
