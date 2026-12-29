"""Assemble an isolated, private Python runtime to exercise local Audit reviews."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def build(runtime, destination):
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

    with ZipFile(runtime) as source:
        assert source.testzip() is None
        for info in source.infolist():
            name = info.filename
            assert name.startswith(("src/edwall_contracts/", "src/tectum/contracts/"))
            assert name.endswith((".py", ".json")) and info.external_attr >> 16 == 0o100644
            add(name, source.read(info))
    module = ROOT / "src/tectum/audit"
    for path in sorted([*module.glob("*.py"), module / "source_policy.json", *module.joinpath("web_assets").glob("*")]):
        if not path.is_file() or path.is_symlink() or path.suffix not in (".html", ".css", ".js", ".py", ".json"):
            raise ValueError("Unexpected file")
        raw = path.read_bytes()
        if path.suffix in (".html", ".css", ".js"):
            assert b"sourceMappingURL=" not in raw and not re.search(rb"[A-Za-z]:\\", raw)
        add(path.relative_to(ROOT).as_posix(), raw)
    manifest = json.dumps(files, sort_keys=True, indent=2).encode()
    (target / "checksums.json").write_bytes(manifest)
    print("Receiver runtime SHA256", sha256(runtime.read_bytes()).hexdigest())
    print("Installed", len(files), "files. Inventory SHA256", sha256(manifest).hexdigest())


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
