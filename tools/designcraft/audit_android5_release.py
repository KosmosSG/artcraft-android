#!/usr/bin/env python3
"""Verify retained Android.5 candidate and rescan exact lockfile, no signing."""
import json,hashlib,sys,tomllib,urllib.request,zipfile
from pathlib import Path
from audit_v0220_android4_retained import query_osv, inventory, digest, check
SOURCE="f25663ff32100b7bed834199ce213c3d534ddaa1"
BASE="6b85f2229f988f713f277097c726eba6e6f17d436dfa64c651192374b8232f8d"
# Independently reviewed against the official RustSec INFO Unmaintained records.
# Exact package/version + advisory ID; unknown advisories remain blocking.
KNOWN_MAINTENANCE={
    "RUSTSEC-2026-0543":"chrono@0.4.45",
    "RUSTSEC-2026-0206":"rustybuzz@0.20.1",
    "RUSTSEC-2026-0192":"ttf-parser@0.25.1",
    "RUSTSEC-2024-0370":"proc-macro-error@1.0.4",
    "RUSTSEC-2026-0371":"zbus_names@4.3.5",
    "RUSTSEC-2026-0370":"zvariant@5.15.1",
    "RUSTSEC-2026-0372":"zvariant_derive@5.15.1",
}
def only_maintenance(adv,subject):
    advisory_id=adv.get("id")
    if KNOWN_MAINTENANCE.get(advisory_id)!=subject or adv.get("severity"):
        return False
    if any(a.startswith(("CVE-","GHSA-")) for a in adv.get("aliases",[])):
        return False
    name,version=subject.split("@")
    # Verify the authoritative RustSec record itself; OSV's export may not
    # preserve the RustSec informational field in database_specific.
    url="https://raw.githubusercontent.com/RustSec/advisory-db/main/crates/"+name+"/"+advisory_id+".md"
    with urllib.request.urlopen(url,timeout=45) as response:
        raw=response.read(256*1024).decode("utf-8")
    import re
    match=re.search(r"^\x60\x60\x60toml\s*\n(.*?)^\x60\x60\x60\s*$",raw,re.M|re.S)
    if not match: return False
    record=tomllib.loads(match.group(1))
    meta=record.get("advisory",{})
    return (meta.get("id")==advisory_id and meta.get("package")==name
            and meta.get("informational")=="unmaintained" and not meta.get("cvss")
            and not meta.get("withdrawn") and not any(a.startswith(("CVE-","GHSA-")) for a in meta.get("aliases",[]))
            and not record.get("versions",{}).get("patched"))
def main():
    retained,stable,out,observed=map(Path,sys.argv[1:5])
    out.mkdir(exist_ok=True,parents=True)
    def one(pattern):
        files=list(retained.rglob(pattern));check(len(files)==1,"ambiguous retained "+pattern);return files[0]
    apk=one("*.apk"); lock=one("Cargo.lock")
    report=json.loads(one("golden-preflight-findings.json").read_text())
    check(report["source_commit"]==SOURCE and report["apk_bytes"]==apk.stat().st_size==81336230 and report["apk_sha256"]==digest(apk),"candidate identity mismatch")
    check(digest(stable)==BASE and stable.stat().st_size==80877478,"stable identity mismatch")
    check(digest(lock)==one("dc-cargo-lock.sha256").read_text().split()[0],"retained lock mismatch")
    inv=inventory(apk); prev=inventory(stable)
    composition={"candidate_sha256":digest(apk),"source_commit":SOURCE,"candidate_bytes":apk.stat().st_size,"previous_bytes":stable.stat().st_size,"delta_bytes":apk.stat().st_size-stable.stat().st_size,"lock_sha256":digest(lock),"largest_entries":sorted([{"path":k,**v} for k,v in inv.items()],key=lambda x:x["stored_bytes"],reverse=True)[:25],"removed_entries":sorted(set(prev)-set(inv)),"added_entries":sorted(set(inv)-set(prev))}
    (out/"apk-composition.json").write_text(json.dumps(composition,indent=2))
    pkgs=tomllib.loads(lock.read_text())["package"]
    registry={(p["name"],p["version"]) for p in pkgs if p.get("source","").startswith("registry+")}
    obs=json.loads(observed.read_text())
    check(obs["source_commit"]==SOURCE and len(obs["registry"])==361,"observed compilation inventory mismatch")
    compiled={(p["name"],p["version"]) for p in obs["registry"]}
    check(compiled<=registry,"compiled version absent from retained lock")
    for name,version in {"rustix":"1.1.6","serde_json":"1.0.157","url":"2.5.9","zip":"9.1.1"}.items():
        check({v for n,v in compiled if n==name}=={version},"remediation version mismatch: "+name)
    pins={p["source"].rsplit("#",1)[-1] for p in pkgs if p.get("source","").startswith("git+")}
    pins.update(("d1cedf0989c950dabd1204e6e343b40510f42feb","6d518fc799681571963842f95b55a6b68431b15a","a517b3846ee8457d84ee4975110bfda6797c44dc"))
    queries=[{"subject":n+"@"+v,"query":{"package":{"ecosystem":"crates.io","name":n},"version":v}} for n,v in sorted(registry)]
    queries.extend({"subject":"git:"+p,"query":{"commit":p}} for p in sorted(pins))
    results=query_osv(queries)
    findings=[]; blockers=[]
    for x in results:
        for v in x["advisories"]:
            with urllib.request.urlopen("https://api.osv.dev/v1/vulns/"+v["id"],timeout=45) as r:
                detail=json.load(r)
            check(detail["id"]==v["id"],"advisory identity mismatch")
            entry={"subject":x["subject"],"compiled":x["subject"] in {n+"@"+v for n,v in compiled} or x["subject"].startswith("git:"),"detail":detail,"verified_maintenance_only":only_maintenance(detail,x["subject"])}
            findings.append(entry)
            if not entry["verified_maintenance_only"] and not detail.get("withdrawn"):
                blockers.append({"subject":entry["subject"],"id":detail["id"],"compiled":entry["compiled"]})
    summary={"source_commit":SOURCE,"candidate_sha256":digest(apk),"lock_sha256":digest(lock),"compiled_registry_count":len(compiled),"full_lock_registry_count":len(registry),"query_count":len(results),"findings":findings,"blocking_findings":blockers,"security_scan_passed":not blockers,"owner_reported_tested":True,"exact_production_apk_device_tested":False}
    (out/"security-rescan.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!="findings"},indent=2))
    check(not blockers,"Unresolved advisories require triage; production build withheld")
if __name__=="__main__":main()
