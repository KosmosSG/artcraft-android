#!/usr/bin/env python3
"""Resolve only the proposed security changes in disposable Android staging. No APK."""
import json,os,re,subprocess,sys,tomllib,urllib.request,time
from pathlib import Path
OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
root=Path.cwd().parents[1]
assert root.name=="designcraft" and "RUNNER_TEMP" in os.environ
assert root.is_relative_to(Path(os.environ["RUNNER_TEMP"]))
manifest=root/"Cargo.toml"
lock=root/"Cargo.lock"
ADVISORIES={"chrono":["RUSTSEC-2026-0543"],"rustix":["RUSTSEC-2026-0486"],
"rustybuzz":["RUSTSEC-2026-0206"],"serde_json":["RUSTSEC-2026-0649","RUSTSEC-2026-0650"],
"ttf-parser":["RUSTSEC-2026-0192"],"url":["RUSTSEC-2026-0592"],
"zip":["GHSA-8hxf-qr8p-62x4","GHSA-m665-v7pm-7grj","GHSA-q7v9-x93c-xqv3",
"RUSTSEC-2026-0367","RUSTSEC-2026-0368","RUSTSEC-2026-0369","RUSTSEC-2026-0429","RUSTSEC-2026-0545","RUSTSEC-2026-0548"]}
def run(args,output=None):
    p=subprocess.run(args,cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if output: (OUT/output).write_text(p.stdout+"\n"+p.stderr)
    if p.returncode: raise RuntimeError("command failed: "+" ".join(args)+"; see retained report")
    return p.stdout
def get_advisory(a):
    for attempt in range(3):
        try:
            with urllib.request.urlopen("https://api.osv.dev/v1/vulns/"+a,timeout=30) as r:
                o=json.loads(r.read(4*1024*1024))
            assert o["id"]==a
            return {k:o.get(k) for k in ("id","summary","aliases","severity","affected","database_specific","references","withdrawn")}
        except (OSError,ValueError,KeyError,AssertionError):
            if attempt==2: raise
            time.sleep(2**attempt)
def versions(name):
    return [p["version"] for p in tomllib.loads(lock.read_text()).get("package",[]) if p["name"]==name]
def semver(v):
    return tuple(map(int,v.split(".")[:3]))
# Snapshot before proposed edits; the generated lock is for this fresh staged graph,
# not the unretained original Android.4 lockfile.
advisories=[get_advisory(a) for ids in ADVISORIES.values() for a in ids]
(OUT/"advisory-details.json").write_text(json.dumps(advisories,indent=2))
run(["cargo","metadata","--format-version","1","--filter-platform","aarch64-linux-android"],"metadata-before.log")
(OUT/"Cargo.before.lock").write_bytes(lock.read_bytes())
for name in ADVISORIES:
    run(["cargo","tree","--target","aarch64-linux-android","-p","designcraft-android","-i",name],"before-"+name+".txt") if len(versions(name))==1 else [(OUT/("before-"+name+"-"+v+".txt")).write_text(subprocess.run(["cargo","tree","--target","aarch64-linux-android","-p","designcraft-android","-i",name+"@"+v],cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT).stdout) for v in versions(name)]
# Preserve the exact original deflate feature set; only change the workspace zip constraint.
s=manifest.read_text()
old='zip = { version = "3", default-features = false, features = ["deflate"] }'
new='zip = { version = "9.0.5", default-features = false, features = ["deflate"] }'
assert s.count(old)==1,"ZIP workspace manifest changed; require review"
manifest.write_text(s.replace(old,new,1))
(OUT/"workspace-zip-change.txt").write_text(old+"\n"+new+"\n")
run(["cargo","metadata","--format-version","1","--filter-platform","aarch64-linux-android"],"metadata-zip.log")
for name,minimum in {"rustix":(1,1,6),"serde_json":(1,0,157),"url":(2,5,9)}.items():
    for v in versions(name):
        if name=="rustix" and semver(v)<(1,0,0): continue
        if semver(v)<minimum:
            run(["cargo","update","-p",name+"@"+v,"--precise",".".join(map(str,minimum))],"update-"+name+"-"+v+".txt")
(OUT/"Cargo.proposed.lock").write_bytes(lock.read_bytes())
metadata=json.loads(run(["cargo","metadata","--locked","--format-version","1","--filter-platform","aarch64-linux-android"],"metadata-after.log"))
pkgs={p["id"]:p for p in metadata["packages"]}
nodes={n["id"]:n for n in metadata["resolve"]["nodes"]}
app=[p["id"] for p in pkgs.values() if p["name"]=="designcraft-android"]
assert len(app)==1
seen=set(); todo=app[:]
while todo:
    k=todo.pop()
    if k in seen: continue
    seen.add(k)
    # Include normal/build dependencies; omit dev-only edges for the shipping graph.
    todo.extend(d["pkg"] for d in nodes[k]["deps"] if any(t["kind"] in (None,"build") for t in d["dep_kinds"]))
graph=[{"name":pkgs[k]["name"],"version":pkgs[k]["version"],"source":pkgs[k]["source"]} for k in sorted(seen)]
(OUT/"android-resolved-graph.json").write_text(json.dumps(graph,indent=2))
minima={"zip":(9,0,5),"rustix":(1,1,6),"serde_json":(1,0,157),"url":(2,5,9)}
remaining=[p for p in graph if p["name"] in minima and not (p["name"]=="rustix" and semver(p["version"])<(1,0,0)) and semver(p["version"])<minima[p["name"]]]
for name in ADVISORIES:
    for v in sorted({p["version"] for p in graph if p["name"]==name}):
        run(["cargo","tree","--locked","--target","aarch64-linux-android","-p","designcraft-android","-i",name+"@"+v],"after-"+name+"-"+v+".txt")
summary={"proposed_graph_packages":len(graph),"resolved_target_versions":{n:sorted({p["version"] for p in graph if p["name"]==n}) for n in ADVISORIES},"remaining_affected_versions":remaining,"maintenance_warnings_pending":["chrono","rustybuzz","ttf-parser"],"apk_built":False,"owner_ready":False}
(OUT/"resolution-summary.json").write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
if remaining: raise RuntimeError("Affected versions remain in Android dependency graph; review reverse paths")
print("Resolution probe passed; compilation, format tests, full advisory recheck and ten-rule evidence still required.")
