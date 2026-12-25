"""Windows reserved-name check available on Python 3.12, where ntpath.isreserved is missing."""
from __future__ import annotations
try:
    from ntpath import isreserved as is_reserved_name
except ImportError:  # Python 3.12: ntpath.isreserved was added in Python 3.13
    _WINDOWS_RESERVED_NAMES = frozenset({
        "AUX", "CON", "CONIN$", "CONOUT$", "NUL", "PRN",
        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "COM\u00b2", "COM\u00b3", "COM\u00b9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
        "LPT\u00b2", "LPT\u00b3", "LPT\u00b9",
    })
    _WINDOWS_RESERVED_CHARS = frozenset(map(chr, range(32))) | frozenset(chr(c) for c in b'"*/:<>?\\|')

    def is_reserved_name(name):
        """Python 3.13+ ntpath.isreserved semantics for a single filename part."""
        if name in (".", ".."):
            return False
        if name[-1:] in (".", " "):
            return True
        if _WINDOWS_RESERVED_CHARS.intersection(name):
            return True
        return name.partition(".")[0].rstrip(" ").upper() in _WINDOWS_RESERVED_NAMES
