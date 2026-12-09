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

def audit_current(pins):
    # Report all catalogue entries, even absent releases or inaccessible assets.
    # Never derive a new trusted pin from live metadata alone.
    source=(ROOT/"launcher-android/app/src/main/java/com/artcraft/launcher/CatalogClient.java").read_text()
    apps=re.findall(r'new App\("([^"]+)","[^"]+",0x[0-9a-fA-F]+\),',source)
    if len(apps)!=13 or len(set(apps))!=13:
        raise RuntimeError("official catalogue scope changed")
    version=re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})-android\.([1-9][0-9]{0,8})")
    pages=json.loads(run("gh","api","--paginate","--slurp","repos/"+CONFIG["repository"]+"/releases?per_page=100"))
    releases=[r for page in pages for r in page if not r.get("draft",True) and not r.get("prerelease",True)]
    rows={}
    with tempfile.TemporaryDirectory(prefix="launcher-latest-audit-") as tmp:
        for app in apps:
            key=app.lower()
            package="com.artcraft."+key
            row={"package":package,"trusted_pin":pins.get(package),"status":"no_stable_release"}
            rows[package]=row
            eligible=[]
            for release in releases:
                tag=release.get("tag_name","")
                prefix=key+"-v"
                match=version.fullmatch(tag[len(prefix):]) if tag.startswith(prefix) else None
                if match: eligible.append((tuple(map(int,match.groups())),release))
            if not eligible:
                continue
            _,release=max(eligible,key=lambda x:x[0])
            tag=release["tag_name"]; v=tag.split("-v",1)[1]
            row["tag"]=tag
            try:
                names={app+"-v"+v+"-arm64-v8a.apk"}
                if key=="wordcraft": names.add("wordcraft-"+v+"-arm64-v8a.apk")
                if key=="pdfcraft": names.add("PDFCraft-v"+v.split("-android.")[0]+"-arm64-release.apk")
                assets=[a for a in release.get("assets",[]) if a.get("name") in names]
                sums=[a for a in release.get("assets",[]) if a.get("name")=="SHA256SUMS.txt"]
                if len(assets)!=1 or len(sums)!=1: raise RuntimeError("missing or ambiguous exact APK/checksum asset")
                apk,sums=assets[0],sums[0]
                prefix="https://github.com/"+CONFIG["repository"]+"/releases/download/"+tag+"/"
                for asset in (apk,sums):
                    if asset.get("state")!="uploaded" or asset.get("browser_download_url")!=prefix+asset["name"]:
                        raise RuntimeError("unexpected asset metadata")
                digest=apk.get("digest") or ""
                if not re.fullmatch(r"sha256:[a-fA-F0-9]{64}",digest) or not 0<apk.get("size",0)<=2*1024**3:
                    raise RuntimeError("missing SHA256 or invalid size")
                if not 0<sums.get("size",0)<=1024*1024: raise RuntimeError("checksum file size invalid")
                folder=pathlib.Path(tmp)/key; folder.mkdir()
                run("gh","release","download",tag,"-R",CONFIG["repository"],"-p","SHA256SUMS.txt","-D",str(folder))
                checksum=(folder/"SHA256SUMS.txt").read_text()
                lines=re.findall(r"^([a-fA-F0-9]{64})\s+\*?([^\r\n]+)$",checksum,re.M)
                found=[h.lower() for h,n in lines if n==apk["name"]]
                if found!=[digest[7:].lower()]: raise RuntimeError("checksum and published digest mismatch")
                record=inspect(package,{"tag":tag,"asset":apk["name"],"sha256":digest[7:].lower(),"bytes":apk["size"]},folder)
                row.update(record)
                (folder/apk["name"]).unlink()
                row["status"]="verified" if pins.get(package)==record["certificate_sha256"] else ("certificate_mismatch" if package in pins else "untrusted_no_independent_pin")
            except Exception as exc:
                row.update(status="audit_incomplete",reason=str(exc)[-1000:])
            print("CURRENT",package,row["status"],row.get("tag",""),flush=True)
    return rows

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
                if package in pins and pins[package]!=a["certificate_sha256"]:
                    raise RuntimeError("historical pair does not match independently pinned certificate")
                pins[package]=a["certificate_sha256"]
            except Exception as exc:
                errors.append({"package":package,"reason":str(exc)[-1000:]})
    if len(set(pins.values()))!=len(pins):
        errors.append({"reason":"two managed apps share a signer; independent identity required"})
    current=audit_current(pins)
    if current["com.artcraft.photocraft"]["status"]!="verified":
        errors.append({"package":"com.artcraft.photocraft","reason":"PhotoCraft current official APK must match corrected independently verified pin"})
    result={"current_catalogue":current,"source_commit":os.environ["GITHUB_SHA"],"registry_pins":CONFIG["registry_pins"],
            "verified_pairs":records,"candidate_pins":pins,"blocking_findings":errors}
    REPORT.write_text(json.dumps(result,indent=2)+"\n")
    if errors:
        raise SystemExit("Certificate audit blocked; see publisher-certificate-audit.json")
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text("".join(f"{k}={v}\n" for k,v in sorted(pins.items()) if k not in CONFIG["registry_pins"]))
    print("Verified",len(pins),"independent publisher certificate pins; no release signing performed.")

if __name__=="__main__":
    main()
