#!/usr/bin/env python3
"""Audit retained Android.4 bytes and observed compiled dependency versions; no build or publish."""
import hashlib,json,os,re,sys,time,urllib.request,urllib.error,zipfile
from pathlib import Path

SOURCE="3eede08424dbd2c900e656522e6d6794ed86c5f6"
BASELINE_SHA="6b85f2229f988f713f277097c726eba6e6f17d436dfa64c651192374b8232f8d"
def check(condition,message):
    if not condition: raise RuntimeError(message)
def digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def inventory(p):
    with zipfile.ZipFile(p) as z:
        check(z.testzip() is None,"ZIP CRC failure")
        rows=z.infolist()
        check(len({x.filename for x in rows})==len(rows),"duplicate ZIP entries")
        check(not any(x.filename.lower().endswith((".jks",".keystore",".p12")) for x in rows),"embedded signing key")
        libs=[x.filename for x in rows if x.filename.startswith("lib/") and x.filename.endswith(".so")]
        check(libs and all(x.startswith("lib/arm64-v8a/") for x in libs),"wrong native ABI")
        return {x.filename:{"bytes":x.file_size,"stored_bytes":x.compress_size,"crc32":f"{x.CRC:08x}"} for x in rows}

def query_osv(queries):
    results=[]
    for i in range(0,len(queries),40):
        batch=queries[i:i+40]
        body=json.dumps({"queries":[q["query"] for q in batch]}).encode()
        for attempt in range(4):
            try:
                req=urllib.request.Request("https://api.osv.dev/v1/querybatch",data=body,headers={"Content-Type":"application/json","User-Agent":"ArtCraft-DesignCraft-audit"},method="POST")
                with urllib.request.urlopen(req,timeout=60) as resp:
                    payload=json.loads(resp.read(8*1024*1024+1))
                items=payload.get("results")
                check(isinstance(items,list) and len(items)==len(batch),"incomplete OSV response")
                for q,entry in zip(batch,items):
                    check(isinstance(entry,dict),"invalid OSV result")
                    results.append({"subject":q["subject"],"advisories":entry.get("vulns",[])})
                break
            except (OSError,ValueError,RuntimeError) as err:
                if attempt==3: raise RuntimeError(f"OSV scan incomplete: {err}")
                time.sleep(2**attempt)
    return results

def main():
    stage,baseline,out,dep=map(Path,sys.argv[1:5])
    out.mkdir(parents=True,exist_ok=True)
    apks=list(stage.rglob("*.apk")); reports=list(stage.rglob("golden-preflight-findings.json"))
    check(len(apks)==len(reports)==1,"ambiguous retained artifact")
    apk=apks[0]; report=json.loads(reports[0].read_text())
    check(report["source_commit"]==SOURCE and report["owner_ready"] is False,"wrong candidate evidence")
    check(digest(apk)==report["apk_sha256"] and apk.stat().st_size==report["apk_bytes"]==80869286,"candidate bytes changed")
    check(digest(baseline)==BASELINE_SHA and baseline.stat().st_size==80877478,"stable baseline bytes changed")
    prior,cur=inventory(baseline),inventory(apk)
    delta={"previous_bytes":baseline.stat().st_size,"candidate_bytes":apk.stat().st_size,
           "candidate_sha256":digest(apk),"reduction_bytes":baseline.stat().st_size-apk.stat().st_size,
           "largest_candidate_entries":sorted([{"path":k,**v} for k,v in cur.items()],key=lambda x:x["stored_bytes"],reverse=True)[:25],
           "added_entries":sorted(set(cur)-set(prior)),"removed_entries":sorted(set(prior)-set(cur)),
           "changed_entries":[{"path":k,"previous":prior[k],"candidate":cur[k]} for k in sorted(set(prior)&set(cur)) if prior[k]!=cur[k]]}
    (out/"apk-composition.json").write_text(json.dumps(delta,indent=2)+"\n")
    d=json.loads(dep.read_text())
    check(d["source_commit"]==SOURCE and len(d["registry"])==362,"dependency inventory mismatch")
    queries=[{"subject":x["name"]+"@"+x["version"],"query":{"package":{"ecosystem":"crates.io","name":x["name"]},"version":x["version"]}} for x in d["registry"]]
    pins=set(d["local_source_pins"].values())
    for x in d["git"]:
        match=re.search(r"[?&]rev=([0-9a-f]{40})(?:#|&|$)",x["source"])
        check(match is not None,"unpinned git dependency")
        pins.add(match.group(1))
    queries.extend({"subject":"git:"+pin,"query":{"commit":pin}} for pin in sorted(pins))
    results=query_osv(queries)
    findings=[x for x in results if x["advisories"]]
    (out/"dependency-osv-results.json").write_text(json.dumps({"inventory_scope":d["source"],"queries":len(results),"findings":findings,"results":results,"complete_lockfile_available":False},indent=2)+"\n")
    print("APK size:",delta["candidate_bytes"],"bytes; delta:",delta["reduction_bytes"],"bytes")
    print("OSV queries completed:",len(results),"subjects with advisories:",len(findings))
    for x in findings: print(x["subject"],", ".join(v.get("id","unknown") for v in x["advisories"]))
    # Even no advisory results are not proof of complete security or a passing ten-rule review.
    check(not findings,"Advisories require triage before test APK handoff")

if __name__=="__main__": main()
