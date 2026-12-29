"""Build and verify a standalone Audit Portable archive."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/portable"))
from build import build


def package(destination):
    destination = Path(destination).resolve()
    if not destination.is_relative_to(ROOT / ".local"):
        raise ValueError("Use an isolated directory inside Audit/.local")
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "Audit-Portable.html"
    build(app)
    contents = {"Audit-Portable.html": app.read_bytes(),
                "README.md": (ROOT / "docs/Portable.md").read_bytes(),
                **{name: (ROOT / name).read_bytes() for name in ("LICENSE", "NOTICE")}}
    archive = destination / "EDWall-Audit-Portable.zip"
    with ZipFile(archive, "x") as target:
        for name, raw in sorted(contents.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            target.writestr(item, raw, ZIP_DEFLATED, 9)
    with ZipFile(archive) as source:
        assert source.namelist() == sorted(contents) and source.testzip() is None
        for name, raw in contents.items():
            assert source.read(name) == raw
            member = source.extract(name, destination / "unpacked")
            assert Path(member).read_bytes() == raw
            print(name, len(raw), sha256(raw).hexdigest())
    checksum = sha256(archive.read_bytes()).hexdigest()
    (destination / "SHA256SUMS.txt").write_bytes(f"{checksum}  {archive.name}\n".encode())
    print(archive.name, archive.stat().st_size, checksum)


if __name__ == "__main__":
    package(sys.argv[1])
