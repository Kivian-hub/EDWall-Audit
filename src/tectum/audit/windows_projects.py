"""Start a named local training workspace using the packaged Audit runtime."""
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .windows_names import is_reserved_name

APP = Path(__file__).resolve().parents[2]
INVENTORY = "SHA256SUMS.txt"
SCOPE = "R03-CHECK"


def select_file(title, pattern, folder=None):
    """Let the operator select an existing file without changing the working directory."""
    from ctypes import wintypes as w

    class OpenFileName(ctypes.Structure):
        _fields_ = [
            ("size", w.DWORD), ("owner", w.HWND), ("instance", w.HINSTANCE),
            ("filters", w.LPCWSTR), ("custom", w.LPWSTR), ("maxCustom", w.DWORD),
            ("index", w.DWORD), ("file", w.LPWSTR), ("maxFile", w.DWORD),
            ("short", w.LPWSTR), ("maxShort", w.DWORD), ("folder", w.LPCWSTR),
            ("title", w.LPCWSTR), ("flags", w.DWORD), ("offset", w.WORD),
            ("extension", w.WORD), ("default", w.LPCWSTR), ("data", w.LPARAM),
            ("hook", ctypes.c_void_p), ("template", w.LPCWSTR), ("reserved", ctypes.c_void_p),
            ("reserved2", w.DWORD), ("extended", w.DWORD),
        ]

    path = ctypes.create_unicode_buffer(32768)
    dialog = OpenFileName()
    dialog.size = ctypes.sizeof(dialog)
    dialog.title = title
    dialog.filters = f"{pattern}\0{pattern}\0\0"
    dialog.index = 1
    dialog.file = ctypes.cast(path, w.LPWSTR)
    dialog.maxFile = len(path)
    dialog.folder = str(folder) if folder else None
    dialog.flags = 0x80000 | 0x1000 | 0x800 | 0x8 | 0x4  # Explorer, existing file and path, no chdir
    library = ctypes.WinDLL("comdlg32", winmode=0x800)
    if not library.GetOpenFileNameW(ctypes.byref(dialog)):
        if library.CommDlgExtendedError():
            raise OSError("dialog")
        raise SystemExit(0)
    return Path(path.value).resolve(strict=True)


def project_options(inventory, folder, new):
    inventory = inventory.resolve(strict=True)
    project = inventory.parent.name
    if (inventory.name != INVENTORY or not inventory.is_file() or
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,23}", project) or is_reserved_name(project)):
        raise ValueError("inventory")
    with inventory.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    lines = raw.decode("utf-8-sig").splitlines()
    if (not lines or len(raw) > 4 * 1024 * 1024 or
            any(not re.fullmatch(r"[a-f0-9]{64} +[^ ]+.*", line) for line in lines)):
        raise ValueError("checksum list")
    entries = [line.split(maxsplit=1) for line in lines]
    if any(len(entry) != 2 for entry in entries):
        raise ValueError("checksum list")
    hashes = {path: digest for digest, path in entries}
    descriptor = "13_Audit/descriptor.json"
    path = inventory.parent / descriptor
    if (len(entries) != len(hashes) or descriptor not in hashes
            or path.resolve(strict=True) != path or not path.is_file()):
        raise ValueError("project description")
    with path.open("rb") as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024 or sha256(data).hexdigest() != hashes[descriptor]:
        raise ValueError("project description")
    details = json.loads(data.decode("utf-8-sig"))
    if (not isinstance(details, dict) or details.get("project") != project
            or details.get("format") != "audit-source-1" or details.get("scope") != SCOPE):
        raise ValueError("project mismatch")
    pin = sha256(raw).hexdigest()
    db = folder / (project + "-" + pin + ".sqlite3")
    if new:
        if any(folder.glob(project + "-" + "?" * 64 + ".sqlite3")) or os.path.lexists(db):
            raise FileExistsError(project)
    elif not db.is_file() or db.resolve(strict=True) != db or db.stat().st_size == 0:
        raise ValueError("existing project")
    options = ["--db", str(db), "--project", project, "--scope", SCOPE]
    return db, options, pin


def launch(args, setup=False):
    command = [sys.executable, "-X", "utf8", "-B", "-u", *args]
    with subprocess.Popen(command, cwd=APP, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8") as child:
        try:
            first = child.stdout.readline().strip()
            info = json.loads(first) if setup else {}
            url = info["url"] if setup else first
            del first
            if not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]{1,5}/?", url):
                raise OSError("startup")
            if setup:
                value = info.pop("code")
                if not re.fullmatch(r"[a-zA-Z0-9_-]{32}", value):
                    raise OSError("setup")
                print("Скопируйте код ниже в окно подготовки. Никому не передавайте код.")
                print("Copy the code below into the setup window. Keep the code private.")
                print(value, flush=True)
                del value
            else:
                print("Адрес для входа на этом ПК / Sign in on this PC", url)
                print("Остановить сервер / Stop the server   Ctrl+C", flush=True)
            os.startfile(url)
            for _ in child.stdout:
                pass
            if child.wait():
                raise OSError("interrupted")
        finally:
            if child.poll() is None:
                child.terminate()


def main(action):
    if action not in ("New", "Open"):
        raise ValueError("action")
    folder = APP / ".local" / "Projects"
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve(strict=True) != folder:
        raise ValueError("folder")
    inventory = select_file("Исходная опись проекта / Original project inventory", INVENTORY)
    db, options, pin = project_options(inventory, folder, action == "New")
    if action == "New":
        launch(["-m", "tectum.audit.training_setup", *options, "--team-inventory", pin], setup=True)
        if project_options(inventory, folder, False)[0] != db:
            raise ValueError("changed inventory")
    if not db.is_file():
        raise ValueError("missing database")
    launch(["-m", "tectum.audit.web", *options, "--sample-data", "--epc-mail",
            "--epc-manifest-sha256", pin, "serve", "--port", "0"])


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except KeyboardInterrupt:
        pass
    except FileExistsError:
        sys.exit("Проект уже создан. Откройте Open Project.cmd. / Project exists. Run Open Project.cmd.")
    except (OSError, ValueError, IndexError, KeyError, RecursionError, subprocess.SubprocessError):
        sys.exit("Проверьте исходную опись, папку проекта и право записи. Распакуйте архив полностью.\n"
                 "Check the original inventory, project folder and write access. Extract the entire archive.")
