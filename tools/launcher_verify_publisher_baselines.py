#!/usr/bin/env python3
"""Audit exact historical public APKs and generate runtime certificate pins for the test build.
No private signing keys, write credentials, release uploads, or live unpinned assets.
"""
import hashlib,json,os,pathlib,re,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
MANIFEST=ROOT/"launcher-android/verified-publisher-baselines.json"
CONFIG=json.loads(MANIFEST.read_text())
TOOLS=pathlib.Path(os.environ["ANDROID_HOME"])/"build-tools/35.0.0"
REPORT=ROOT/"preflight/publisher-certificate-audit.json"
OUTPUT=ROOT/"launcher-android/app/src/main/assets/verified-signers.properties"

def run(*args):
    return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)

def inspect(package,entry,folder):
    run("gh","release","download",entry["tag"],"-R",CONFIG["repository"],
        "-p",entry["asset"],"-D",str(folder))
    apk=folder/entry["asset"]
    with apk.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=entry["sha256"] or apk.stat().st_size!=entry["bytes"]:
        raise RuntimeError("pinned release bytes mismatch: "+entry["tag"])
    badging=run(str(TOOLS/"aapt"),"dump","badging",str(apk))
    m=re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",badging,re.M)
    if not m or m[1]!=package:
        raise RuntimeError("package identity mismatch: "+entry["tag"])
    expected=entry["tag"].split("-v",1)[1]
    if m[3]!=expected:
        raise RuntimeError("versionName mismatch: "+entry["tag"]+" "+m[3])
    certs=run(str(TOOLS/"apksigner"),"verify","--verbose","--print-certs",str(apk))
    signers=re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})$",certs,re.M)
    if len(signers)!=1:
        raise RuntimeError("expected exactly one current signer: "+entry["tag"])
    return {**entry,"package":m[1],"version_code":int(m[2]),"version_name":m[3],"certificate_sha256":signers[0].lower()}

def main():
    REPORT.parent.mkdir(exist_ok=True)
    records={}
    pins=dict(CONFIG["registry_pins"])
    errors=[]
    with tempfile.TemporaryDirectory(prefix="launcher-cert-audit-") as tmp:
        for package,pair in CONFIG["baseline_pairs"].items():
            try:
                results=[]
                for index,entry in enumerate(pair):
                    folder=pathlib.Path(tmp)/package/str(index)
                    folder.mkdir(parents=True)
                    print("Verify",entry["tag"],flush=True)
                    results.append(inspect(package,entry,folder))
                    (folder/entry["asset"]).unlink()
                records[package]=results
                a,b=results
                if a["certificate_sha256"]!=b["certificate_sha256"] or a["version_code"]>=b["version_code"]:
                    raise RuntimeError("signer continuity or versionCode mismatch")
                pins[package]=a["certificate_sha256"]
            except Exception as exc:
                errors.append({"package":package,"reason":str(exc)[-1000:]})
    if len(set(pins.values()))!=len(pins):
        errors.append({"reason":"two managed apps share a signer; independent identity required"})
    result={"source_commit":os.environ["GITHUB_SHA"],"registry_pins":CONFIG["registry_pins"],
            "verified_pairs":records,"candidate_pins":pins,"blocking_findings":errors}
    REPORT.write_text(json.dumps(result,indent=2)+"\n")
    if errors:
        raise SystemExit("Certificate audit blocked; see publisher-certificate-audit.json")
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text("".join(f"{k}={v}\n" for k,v in sorted(pins.items()) if k not in CONFIG["registry_pins"]))
    print("Verified",len(pins),"independent publisher certificate pins; no release signing performed.")

if __name__=="__main__":
    main()
