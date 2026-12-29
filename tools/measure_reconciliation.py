"""Reproducible offline timing of a fresh Python Audit process and a warm filesystem cache."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import time


def tag(i):
    return str(i).zfill(36)


def source(i):
    return ("USD","-1.25") if i%3 else ("EUR","2.01")


def make(directory,n):
    directory.mkdir()
    with (directory/"work.csv").open("x",encoding="utf8",newline="") as a, (
            directory/"assignments.csv").open("x",encoding="utf8",newline="") as b:
        a.write("work_id,cost,currency\n")
        b.write("assignment_id,work_id,contractor\n")
        for i in range(n):
            unit,amount=source(i)
            a.write(f"{tag(i)},{amount},{unit}\n")
            if i%20:
                b.write(f"A{i},{tag(i)},Team\n")
                if i%20==1:
                    b.write(f"B{i},{tag(i)},Other\n")


def peak():
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes as win
        class Counters(ctypes.Structure):
            _fields_=[("size",win.DWORD),("faults",win.DWORD),("working_max",ctypes.c_size_t),
                      ("working",ctypes.c_size_t),("more",ctypes.c_size_t*6)]
        mem=Counters()
        mem.size=ctypes.sizeof(mem)
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.GetCurrentProcess.restype=win.HANDLE
        query=ctypes.WinDLL("psapi",use_last_error=True).GetProcessMemoryInfo
        query.argtypes=[win.HANDLE,ctypes.POINTER(Counters),win.DWORD]
        if not query(kernel.GetCurrentProcess(),ctypes.byref(mem),mem.size):
            raise ctypes.WinError(ctypes.get_last_error())
        return mem.working_max
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024)


def single(directory,n):
    from tectum.audit import load_csv, ps01_profile
    from tectum.audit.report import build_report
    start,cpu=time.perf_counter(),time.process_time()
    a,b=directory/"work.csv",directory/"assignments.csv"
    profile=ps01_profile(a,b)
    inputs=[load_csv(f,version="R2") for f in (a,b)]
    loaded=time.perf_counter()
    result=build_report(profile,inputs[0],inputs[1:],scope="training",as_of="2026-12-27T12:00:00Z")
    end,cpu_end=time.perf_counter(),time.process_time()
    memory=peak()
    assert result["calculation"]["approvalBlocked"] and result["calculation"]["completeTotals"]
    counts=Counter()
    per_unit=defaultdict(lambda:defaultdict(Decimal))
    digest=sha256()
    rows=result["reconciliation"]["contributions"]
    assert len(rows)==n
    for i,row in enumerate(rows):
        unit,amount=source(i)
        matches=0 if not i%20 else 2 if i%20==1 else 1
        status=("unassigned","unique","ambiguous")[matches]
        assert (row["id"],row["distribution"],row["unit"],row["source"],row["matches"])==(tag(i),status,unit,amount,matches)
        assert row["locators"][:2]==[f"work.csv#B{i+2}",f"work.csv#C{i+2}"]
        assert Decimal(row["joined"])==Decimal(amount)*matches
        counts[status]+=1
        bucket=per_unit[unit]
        bucket["source"]+=Decimal(amount)
        bucket["joined"]+=Decimal(amount)*matches
        bucket["assigned" if matches==1 else status]+=Decimal(amount)
        digest.update(json.dumps(row,sort_keys=True).encode()+b"\n")
    totals=result["reconciliation"]["totals"]
    assert len(totals)==2
    for row in totals:
        assert {k:Decimal(v) for k,v in row.items() if k!="id"}==per_unit[row["id"]]
    for row in result["details"]:
        digest.update(json.dumps(row,sort_keys=True).encode()+b"\n")
    return dict(rows=n,readSeconds=loaded-start,calculationSeconds=end-loaded,seconds=end-start,
                cpuSeconds=cpu_end-cpu,peakBytes=memory,states=counts,totals=totals,details=len(result["details"]),
                result=digest.hexdigest(),sourceSha256=profile["sourceRef"]["sha256"],
                recipientSha256=profile["steps"][0]["rightRef"]["sha256"])


def run(dest,repeat,media,sizes):
    dest.mkdir()
    meta=dict(processor=platform.processor(),logical=os.cpu_count(),os=platform.platform(),python=sys.version,
              media=media,cache="fresh interpreter, inputs pre-read before timing, filesystem cache not cleared",
              measurement="read plus calculation, excludes interpreter startup and independent assertions. Peak process working set.",
              runs=repeat)
    (dest/"platform.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
    for n in sizes:
        directory=dest/str(n)
        make(directory,n)
        runs=[]
        for i in range(repeat):
            cmd=[sys.executable,"-B",str(Path(__file__).resolve()),"--single",str(n),str(directory)]
            with (directory/f"run-{i+1}.json").open("xb") as stream:
                result=subprocess.run(cmd,stdout=stream,stderr=subprocess.STDOUT)
            print(n,i+1,"exit",result.returncode,flush=True)
            text=(directory/f"run-{i+1}.json").read_text(encoding="utf8")
            if result.returncode:
                print(text,flush=True)
                result.check_returncode()
            record=json.loads(text)
            runs.append(record)
            print(round(record["seconds"],3),record["peakBytes"],record["result"],flush=True)
        for key in ("sourceSha256","recipientSha256","result","details","states","totals"):
            assert all(row[key]==runs[0][key] for row in runs),key
        summary=dict(medianSeconds=median(r["seconds"] for r in runs),
                     medianCpu=median(r["cpuSeconds"] for r in runs),maxPeak=max(r["peakBytes"] for r in runs),
                     hash=runs[0]["result"],counts=runs[0]["states"],totals=runs[0]["totals"])
        if repeat>=30:
            from math import ceil
            summary["p95Seconds"]=sorted(r["seconds"] for r in runs)[ceil(.95*repeat)-1]
        (directory/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--single",type=int)
    parser.add_argument("--media")
    parser.add_argument("--repeat",type=int,default=5)
    parser.add_argument("--sizes",type=int,nargs="+",default=[1000,10000,100000])
    args=parser.parse_args()
    if args.single:
        for file in args.folder.glob("*.csv"):
            file.read_bytes()
        print(json.dumps(single(args.folder,args.single)))
    else:
        if args.repeat<1 or not args.media or min(args.sizes)<100:
            parser.error("Specify storage medium and positive repetitions for at least 100 rows.")
        run(args.folder.resolve(),args.repeat,args.media,args.sizes)
