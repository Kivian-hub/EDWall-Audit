"""High-confidence local-only secret/local-path scan for Audit candidate tracked files."""
from __future__ import annotations
import argparse, json, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
    ("stripe-secret", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b")),
    ("generic-api-secret", re.compile(r"(?i)\b(?:api[_-]?key|client[_-]?secret|auth[_-]?token|access[_-]?token|secret[_-]?key)\s*[:=]\s*[\"'][^\"'\s]{16,}[\"']")),
    ("local-machine-path", re.compile(r"(?<![A-Za-z])[A-Za-z]:\\|/Us" r"ers/|/ho" r"me/")),
]
SKIP_DIRS = {".git", ".local", "legacy", "verification", "__pycache__", ".pytest_cache", ".venv", "node_modules"}
def tracked(root):
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return [p for p in out.decode("utf-8").split("\0") if p]
def all_files(root):
    out=[]
    for p in root.rglob("*"):
        rel=p.relative_to(root)
        if p.is_file() and not (set(rel.parts) & SKIP_DIRS): out.append(rel.as_posix())
    return sorted(out)
def scan(root, files):
    findings=[]; scanned=0
    for rel in files:
        p=root/rel
        if not p.is_file(): findings.append({"path":rel,"kind":"missing"}); continue
        raw=p.read_bytes()
        if b"\0" in raw[:8192]: continue
        try: text=raw.decode("utf-8")
        except UnicodeDecodeError: continue
        scanned+=1
        for i,line in enumerate(text.splitlines(),1):
            for kind,pat in PATTERNS:
                if pat.search(line):
                    findings.append({"path":rel,"line":i,"kind":kind,"match":pat.search(line).group(0)[:80]})
    return scanned, findings
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tracked",action="store_true",help="scan git-index files (committed or staged)")
    ap.add_argument("--all-files",action="store_true",help="scan the exported tree without git metadata")
    ap.add_argument("--json",type=Path)
    a=ap.parse_args()
    if a.tracked == a.all_files: ap.error("choose exactly one of --tracked or --all-files")
    files=tracked(ROOT) if a.tracked else all_files(ROOT)
    scanned,findings=scan(ROOT,files)
    out={"schema":"ew07-audit-secret-scan-1","mode":"tracked" if a.tracked else "all-files","filesScanned":scanned,"findings":findings,"findingCount":len(findings),"ok":not findings,"patterns":[k for k,_ in PATTERNS]}
    text=json.dumps(out,ensure_ascii=False,indent=2)+"\n"
    if a.json: a.json.write_text(text,encoding="utf-8")
    print(json.dumps({k:out[k] for k in ("schema","mode","filesScanned","findingCount","ok")}))
    return 0 if out["ok"] else 1
if __name__=="__main__": raise SystemExit(main())
