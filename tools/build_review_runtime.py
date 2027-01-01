"""Assemble an isolated, Python runtime to exercise local Audit reviews."""
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def build(destination):
    target = destination.resolve()
    if not target.is_relative_to(ROOT / ".local"):
        raise ValueError("Choose an empty local build directory.")
    target.mkdir(parents=True, exist_ok=False)
    files = {}

    def add(name, raw):
        item = target / name
        if item.resolve().is_relative_to(target / "src") and name not in files:
            item.parent.mkdir(parents=True, exist_ok=True)
            with item.open("xb") as output:
                output.write(raw)
            assert item.read_bytes() == raw
            files[name] = sha256(raw).hexdigest()
        else:
            raise ValueError("Unexpected or duplicate component")

    module = ROOT / "src/tectum/audit"
    for path in sorted([*module.glob("*.py"), *(p for p in (module / "_wire").rglob("*") if p.is_file() and p.suffix in {".py", ".json"}), module / "source_policy.json", *module.joinpath("web_assets").glob("*")]):
        if not path.is_file() or path.is_symlink() or path.suffix not in (".html", ".css", ".js", ".py", ".json"):
            raise ValueError("Unexpected file")
        raw = path.read_bytes()
        if path.suffix in (".html", ".css", ".js"):
            assert b"sourceMappingURL=" not in raw and not re.search(rb"[A-Za-z]:\\", raw)
        add(path.relative_to(ROOT).as_posix(), raw)
    manifest = json.dumps(files, sort_keys=True, indent=2).encode()
    (target / "checksums.json").write_bytes(manifest)
    print("Installed", len(files), "files. Inventory SHA256", sha256(manifest).hexdigest())


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
