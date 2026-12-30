"""Adaptive prefetch for 64-frame checked ITCH calls. See PROTOCOL.md."""
import argparse
from collections import Counter
from functools import cache
from hashlib import sha256
from itertools import product
import json
import math
import os
from pathlib import Path
import platform
import re
from statistics import median
import time

import native as n
from native import HERE, LANES, PARTS, PASSES, CC, B, E, a, prior, check, streams
from latency import histogram, quantile, positive, QUANTILES, paired, value, estimate

ARCHIVE = HERE/"measurements.zip"
VERSION = "Locality v1"
SEEDS = (0x4C4F4301, 0x4C4F4302, 0x4C4F4303)
CELLS = tuple(product(CC, streams.CASES))
SIZE = PASSES * streams.WINDOWS


def design():
    return {f:a.sha(HERE/f) for f in ("experiment.py","PROTOCOL.md")}


def schedule(session):
    rng = prior.measure.splitmix64(SEEDS[session-1])
    square = {}
    for cell in CELLS:
        paths = sorted(LANES,key=lambda _:next(rng))
        rows = [[paths[(i+j)%8] for j in (0,1,7,2,6,3,5,4)] for i in range(8)]
        square[cell]=sorted(rows,key=lambda _:next(rng))
    for block in range(8):
        for cell in sorted(CELLS,key=lambda _:next(rng)):
            for pos,lane in enumerate(square[cell][block]):
                yield cell,block,pos,lane


def metadata(build,session,cpu,slot):
    (cc,case),block,pos,lane=slot
    exe=f"{cc}-{n.engine(lane)}-release"
    return dict(cc=cc,case=case,sha=build["refs"][case]["sha"],lane=lane,
                session=session,cpu=cpu,block=block+1,position=pos+1,phase=(session+block-1)%3,
                exe=exe,binary=build["bins"][exe]["sha"])


@cache
def parts(case):
    return {name:cnt*PASSES for i,name in enumerate(PARTS) if (cnt:=n.groups(case).count(i))}


def merge(*hists):
    result=Counter()
    for hist in hists:
        result.update(dict(hist))
    return [list(item) for item in sorted(result.items())]


def process(row,meta,ref):
    cells=parts(meta["case"])
    fields={"clock","windows","output","routes","pre","post","aux","elapsed","context","faults"}
    check(set(row)==set(meta)|fields|set(cells) and all(row[k]==v for k,v in meta.items()),
          "Incorrect fields, build or schedule")
    state,routes=n.outcomes(ref,"release",meta["lane"])
    check(row["output"]==state, "Incorrect observer state")
    check(row["routes"]==sha256(bytes.fromhex(routes)).hexdigest(), "Routing mismatch")
    for name in ("aux","context","faults"):
        check(type(row[name]) is int and row[name]>=0, "Invalid diagnostics")
    for name in ("pre","post"):
        check(len(row[name])==3 and all(positive(t) and positive(dt) for t,dt in row[name]),"Clock")
    scales=[t/dt for t,dt in row["pre"]+row["post"]]
    scale=median(scales)
    elapsed=row["elapsed"]
    check(len(elapsed)==3 and all(len(x)==PASSES and all(map(positive,x)) for x in elapsed),
          "Missing whole pass")
    for pop,size in dict(windows=SIZE,clock=SIZE,**cells).items():
        histogram(row[pop],size)
    check(merge(*(row[k] for k in cells))==row["windows"],"Phase bins disagree")
    hists={k:row[k] for k in ("windows","clock",*cells)}
    for tag in ("hot","wide"):
        if tag in cells:
            hists["all_"+tag]=merge(row[tag],row.get("enter_"+tag,[]))
    ticks={pop:{q:quantile(h,v) for q,v in QUANTILES.items()} for pop,h in hists.items()}
    check(all(v>0 for group in ticks.values() for v in group.values()),"Zero elapsed ticks")
    return dict(ticks=ticks,scale=scale,drift=(max(scales)-min(scales))/scale,
                plain=median(elapsed[1])/streams.FRAMES, instrumented=median(elapsed[0])/streams.FRAMES,
                context=row["context"],faults=row["faults"])


def verify_build(info):
    check(info["sources"]==n.sources() and info["flags"]==n.FLAGS and info["pins"]==n.dense.c.PINS
          and set(info["tools"])==set(CC),"Source, compiler or flag drift")
    check(set(info["refs"])==set(streams.CASES) and set(info["bins"])=={"-".join(j) for j in n.BUILDS},
          "Missing inputs or probes")
    for job in n.BUILDS:
        entry=info["bins"]["-".join(job)]
        check(re.fullmatch("[0-9a-f]{64}",entry["sha"]) and
              entry["audit"]==[list(c) for c in n.audit_cases(*job[1:])],"Bad preflight")


def session_rows(build,i,cpu,rows):
    result={}
    aux=set()
    for slot,row in zip(schedule(i),rows,strict=True):
        meta=metadata(build,i,cpu,slot)
        rec=process(row,meta,build["refs"][meta["case"]])
        result.setdefault("/".join(slot[0]),{}).setdefault(meta["lane"],[]).append(rec)
        aux.add(row["aux"])
    check(len(aux)==1,"TSC_AUX changed")
    return result


def decision(runs,cc,case):
    k=cc+"/"+case
    direct=paired(runs,k,"guard","direct")
    hinted=paired(runs,k,"guard","hint16")
    out={"direct":direct,"hint16":hinted}
    if case in ("hot","rotate"):
        out["pass"]=direct["within"]
    elif case=="wide":
        out["pass"]=max(direct["ratios"])<=.95 and direct["wins"]>=16 and hinted["within"]
    else:
        hot=paired(runs,k,"guard","direct",pop="all_hot")
        wide=paired(runs,k,"guard","hint16",pop="all_wide")
        out.update(hot=hot,wide=wide)
        out["pass"]=hot["within"] and wide["within"] and direct["within"]
    # The prior study's nine-of-twelve lead flag has no meaning with 24 pairs.
    for result in list(out.values()):
        if isinstance(result,dict):
            result.pop("lead")
    return out


def reduce_runs(plan,files):
    check(plan["version"]==VERSION and plan["seeds"]==list(SEEDS) and plan["design"]==design()
          and re.fullmatch("[0-9a-f]{40}",plan["revision"]), "Study changed")
    build=plan["build"]
    verify_build(build)
    sessions=plan["sessions"]
    check(len(sessions)==len({s["host"]["cpu"] for s in sessions})==3,"Incomplete sessions")
    runs=[]
    for i,s in enumerate(sessions,1):
        cpu=s["host"]["cpu"]
        check(s["before"]["affinity"]==s["after"]["affinity"]==[cpu] and
              math.isfinite(s["elapsed"]) and s["elapsed"]>0,"Session invalid")
        runs.append(session_rows(build,i,cpu,E.jsonl(files[f"run-{i}.jsonl"])))
    tests={cc+"/"+case:decision(runs,cc,case) for cc,case in CELLS}
    return dict(runs=runs,tests=tests)


def verify(archive=ARCHIVE,inputs=False):
    files=E.read_zip(archive)
    check(set(files)=={"plan.json","summary.json","run-1.jsonl","run-2.jsonl","run-3.jsonl"},
          "Unexpected members")
    plan=json.loads(files["plan.json"])
    summary=reduce_runs(plan,files)
    check(prior.consistent(json.loads(files["summary.json"]),summary),"Derived results differ")
    if inputs:
        for case in streams.CASES:
            check(n.reference(streams.make(case))==plan["build"]["refs"][case],"Independent oracle drift")
    return plan,summary


def collect(work,out,cpus):
    check(len(set(cpus))==len(cpus)==3 and set(cpus)<=os.sched_getaffinity(0),"Need three allowed CPUs")
    build=json.loads((work/"build.json").read_bytes())
    verify_build(build)
    plan=dict(version=VERSION,seeds=list(SEEDS),revision=prior.checkout(),design=design(),
              build=build,sessions=[])

    def intact():
        check(prior.checkout()==plan["revision"] and design()==plan["design"],"Checkout changed")
        n.intact(work,build)

    intact()
    out.mkdir(parents=True)
    for i,cpu in enumerate(cpus,1):
        os.sched_setaffinity(0,{cpu})
        host=prior.machine(cpu)
        time.sleep(2)
        before=prior.snapshot()
        start=time.monotonic()
        with (out/f"run-{i}.jsonl").open("x",buffering=1) as f:
            for j,slot in enumerate(schedule(i)):
                meta=metadata(build,i,cpu,slot)
                if j%64==0:
                    print(prior.utc(),"session",i,"process",j+1,flush=True)
                check(os.sched_getaffinity(0)=={cpu},"Affinity drift")
                row=n.execute(work,meta["exe"],meta["lane"],meta["case"],meta["phase"])
                check(set(row).isdisjoint(meta),"Unexpected fields")
                ref=build["refs"][meta["case"]]
                check(row["routes"]==n.decisions(ref,meta["lane"]),"Incorrect decision sequence")
                row["routes"]=sha256(bytes.fromhex(row["routes"])).hexdigest()
                row.update(meta)
                process(row,meta,ref)
                f.write(json.dumps(row,separators=(",",":"))+"\n")
        plan["sessions"].append(dict(host=host,before=before,after=prior.snapshot(),elapsed=time.monotonic()-start))
        B.write(out/"plan.json",plan)
        intact()
    files={p.name:p.read_bytes() for p in sorted(out.iterdir())}
    files["summary.json"]=json.dumps(reduce_runs(plan,files),separators=(",",":")).encode()
    (out/"summary.json").write_bytes(files["summary.json"])
    archive=out/"measurements.zip"
    E.write_zip(archive,files)
    verify(archive,True)
    print("Verified",archive,a.sha(archive))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="cmd",required=True)
    build=sub.add_parser("build")
    build.add_argument("--work",type=Path,required=True)
    build.add_argument("--cache",type=Path)
    build.add_argument("--jobs",type=int,default=4)
    build.add_argument("--gcc",default="g++")
    build.add_argument("--clang",default="clang++-19")
    run=sub.add_parser("collect")
    run.add_argument("--work",type=Path,required=True)
    run.add_argument("--out",type=Path,required=True)
    run.add_argument("--cpus",type=int,nargs=3,required=True)
    sub.add_parser("verify").add_argument("archive",nargs="?",type=Path,default=ARCHIVE)
    args=cli.parse_args()
    if args.cmd=="verify":
        verify(args.archive,True)
        print("Verified schedules, clocks, histograms, digests and decisions")
    else:
        check(platform.system()=="Linux" and platform.machine()=="x86_64","Need Linux x86-64")
        if args.cmd=="build":
            n.build(args.work.resolve(),dict(gcc=args.gcc,clang=args.clang),args.jobs,args.cache)
        else:
            collect(args.work.resolve(),args.out.resolve(),args.cpus)
