#!/usr/bin/env python3
"""Exact retained artifacts: evidence and blockers, never sign/publish."""
import json, os, re, subprocess, sys, zipfile
from pathlib import Path
from audit_v0220_android4_retained import digest, inventory, check
import hashlib
TEST="f25663ff32100b7bed834199ce213c3d534ddaa1"
PROD="8cc67af19c1ae4ab22724c8f03a0d5e294ec1b54"
CERT="c45236b436cbfbfbeade716b11cb24a50a795a6af3f147132ce6f19753fea394"
def one(root,pattern):
    files=list(root.rglob(pattern))
    check(len(files)==1,"ambiguous "+pattern+" in "+str(root))
    return files[0]
def payload(apk):
    inventory(apk)
    with zipfile.ZipFile(apk) as z:
        return {n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()
                if not (n.upper().startswith("META-INF/") and n.upper().endswith((".SF",".RSA",".DSA",".EC","MANIFEST.MF")))}
def output(args):
    return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)
def main():
    t,p,s,stable,out=map(Path,sys.argv[1:])
    out.mkdir(exist_ok=True)
    ta,pa,ba=one(t,"*.apk"),one(p,"*.apk"),one(stable,"*.apk")
    for root,apk,source in ((t,ta,TEST),(p,pa,PROD)):
        findings=json.loads(one(root,"golden-preflight-findings.json").read_text())
        check(findings["source_commit"]==source and findings["apk_sha256"]==digest(apk) and findings["apk_bytes"]==apk.stat().st_size==81336230,"candidate provenance")
        check(one(root,"SHA256SUMS.txt").read_text().split()[0]==digest(apk),"APK checksum")
        check(digest(one(root,"Cargo.lock"))==one(root,"dc-cargo-lock.sha256").read_text().split()[0],"lock checksum")
    check(digest(ba)=="6b85f2229f988f713f277097c726eba6e6f17d436dfa64c651192374b8232f8d","baseline checksum")
    check(digest(one(t,"Cargo.lock"))==digest(one(p,"Cargo.lock")),"production dependency lock differs")
    scan=json.loads(one(s,"security-rescan.json").read_text())
    check(scan["source_commit"]==TEST and scan["candidate_sha256"]==digest(ta) and scan["lock_sha256"]==digest(one(p,"Cargo.lock")) and scan["security_scan_passed"] is True and scan["blocking_findings"]==[],"security evidence mismatch")
    bt=Path(os.environ["ANDROID_HOME"])/"build-tools/35.0.0"
    def inspect(apk,label,package,version,code,cert):
        bad=output([str(bt/"aapt2"),"dump","badging",str(apk)])
        sig=output([str(bt/"apksigner"),"verify","--verbose","--print-certs",str(apk)])
        xml=output([str(bt/"aapt"),"dump","xmltree",str(apk),"AndroidManifest.xml"])
        (out/(label+"-badging.txt")).write_text(bad)
        (out/(label+"-certificate.txt")).write_text(sig)
        (out/(label+"-manifest.txt")).write_text(xml)
        check("name='"+package+"'" in bad and "versionName='"+version+"'" in bad and "versionCode='"+str(code)+"'" in bad,"package/version mismatch")
        check(cert.lower() in sig.lower(),"signer mismatch")
        check("native-code: 'arm64-v8a'" in bad,"ABI")
        return set(re.findall(r"uses-permission(?:-sdk-\d+)?: name='([^']+)'",bad)),xml
    tp,tx=inspect(ta,"test","com.artcraft.designcraft.test","0.22.0-android.5",16800020,"CN=ArtCraft Android Builder")
    pp,px=inspect(pa,"production","com.artcraft.designcraft","0.22.0-android.5",16800020,"CN=ArtCraft Android Builder")
    bp,bx=inspect(ba,"stable","com.artcraft.designcraft","0.22.0-android.3",16800018,CERT)
    check(tp==pp==bp,"permission mismatch")
    check("enableOnBackInvokedCallback" in px and "enableOnBackInvokedCallback" in tx,"Back manifest attribute missing")
    a,b=payload(ta),payload(pa)
    changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k])
    added=sorted(b.keys()-a.keys());removed=sorted(a.keys()-b.keys())
    # Package-dependent manifest/resources/DEX must be reviewed, never assume parity.
    native=[k for k in a if k.startswith("lib/") and k.endswith(".so")]
    unexpected=[k for k in changed if not (k in ("AndroidManifest.xml","resources.arsc") or re.fullmatch(r"classes\d*\.dex",k))]
    report={"tested_sha256":digest(ta),"production_sha256":digest(pa),"tested_source":TEST,"production_source":PROD,"lock_sha256":digest(one(p,"Cargo.lock")),"size_bytes":pa.stat().st_size,"stable_size_bytes":ba.stat().st_size,"permissions":sorted(pp),"native_libraries":{k:{"test":a[k],"production":b.get(k)} for k in native},"changed_entries":changed,"added_entries":added,"removed_entries":removed,"unexpected_changed_entries":unexpected,"security_queries":scan["query_count"],"security_blockers":scan["blocking_findings"],"owner_reported_tested_disposable_candidate":True,"exact_signed_production_tested":False}
    (out/"payload-parity.json").write_text(json.dumps(report,indent=2))
    check(native and all(a[k]==b.get(k) for k in native),"native library mismatch: investigate before signing")
    check(not unexpected and not added and not removed,"unexpected payload differences")
    # Build logs establish actual test execution. Never store raw logs in audit artifact.
    log=(out/"production-job.log").read_text(errors="replace")
    log=re.sub(r"\x1b\[[0-9;]*[A-Za-z]","",log)
    counts=[int(m) for m in re.findall(r"test result: ok\. (\d+) passed; 0 failed; 0 ignored",log)]
    check(all(x in counts for x in (31,32,216,144,11)),"format regression evidence missing")
    evidence={"source_commit":PROD,"apk_sha256":digest(pa),"apk_size_bytes":pa.stat().st_size,"baseline":"designcraft-v0.22.0-android.3","format_tests_passed":434,"security_scan_queries":scan["query_count"],"security_blockers":[],"native_payload_identical":True,
              "assessment":{"code_review":"Scoped source review and protected host checks; package-dependent DEX/manifest review outstanding",
              "performance":"Wheel repaint timing host tests passed; comparable startup/open/save and frame measurements not supplied",
              "memory":"Font scanner bounds retained; device RSS/PSS not measured",
              "gpu":"Protected renderer and native libraries unchanged between candidates; device GPU measurements not supplied",
              "input":"Back handler source tests, native pen/wheel guards and owner-reported test approval; exact signed APK pending",
              "battery_thermal":"Repaint scheduling reviewed; battery/thermal measurements unavailable",
              "security":"Exact lock rescan passed; temporary signatures verified; permanent signer pending",
              "ui_ux":"Approved branding and updater newline guards passed; owner-reported test approval",
              "apk_size":"81,336,230 bytes; +458,752 vs stable; same bytes as tested candidate; owner requested release after size disclosure",
              "regression":"434 host format tests passed; exact signed production device test pending"},
              "release_ready":False,"outstanding":["Review package-dependent payload differences", "Complete applicable workload evidence or explicit permitted nonblocking measurement exception", "Permanent signature and exact signed production device acceptance"]}
    (out/"release-evidence-draft.json").write_text(json.dumps(evidence,indent=2))
    print(json.dumps(report,indent=2))
    print("Retained payload comparison passed; release evidence is a draft, no signing or publishing.")
if __name__=="__main__": main()
