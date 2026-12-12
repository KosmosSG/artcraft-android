#!/usr/bin/env python3
"""Prepare and validate evidence for the isolated launcher test, never a release."""
import hashlib,json,os,pathlib,re,subprocess,sys,xml.etree.ElementTree as ET,zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=ROOT/"preflight"
APK=ROOT/"launcher-android/app/build/outputs/apk/debug/app-debug.apk"
R=json.loads((ROOT/"launcher-android/owner-test-review.json").read_text())
BASE=R["baseline_source"]
SOURCE=os.environ["GITHUB_SHA"]
def require(ok,msg):
    if not ok: raise SystemExit("STOP: "+msg)
def digest(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(*args):return subprocess.check_output(args,cwd=ROOT)
def test_summary(folder):
    files=list(folder.glob("TEST-*.xml"))
    require(bool(files),"unit test results missing: "+str(folder))
    sums=dict(tests=0,failures=0,errors=0,skipped=0)
    names=[]
    for file in files:
        node=ET.parse(file).getroot()
        for k in sums:sums[k]+=int(node.attrib.get(k,0))
        names += [x.attrib.get("name","") for x in node.iter("testcase")]
    require(sums["tests"]>=16 and all(sums[k]==0 for k in ("failures","errors","skipped")),"unit tests not all passed")
    for name in ["roundTripAndExactTag","deduplicatesAndRejectsMalformed","detectsReplacedAssetAndConflictingChecksum","rejectsWrongUrlDuplicateAssetsAndDraft","rejectsMissingDigestAndUnboundedSize","knownPublisherPinsAreIndependent","columnsRespondToWidthAndTextScale","actionsStackOnNarrowOrLargeText","sidebarAdaptsToOrientationAndFontScale","compactFooterProtectsTextAtLargeScale","footerReservesCardPaddingAndAccessibilitySpace"]:
        require(name in names,"missing regression test "+name)
    return sums
def cert(path):
    data=path.read_text()
    signers=re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})$",data,re.M)
    require(len(signers)==1,"single verified certificate required")
    return signers[0].lower()
def gate(method,evidence,device=(),status="pass",reason=None):
    row={"preflight_status":status,"method":method,"evidence":list(evidence),"device_pending":list(device)}
    if reason:row["reason"]=reason
    return row
require(run("git","rev-parse","HEAD").decode().strip()==SOURCE,"wrong source checkout")
require(run("git","rev-parse","HEAD^").decode().strip()==R["reviewed_parent"],"review must be refreshed for new source")
require(R["blocking_findings"]==[],"review has blockers")
measure=json.loads((P/"build-measurements.json").read_text())
require(measure["source_commit"]==SOURCE and measure["candidate_sha256"]==digest(APK),"stale build measurements")
size=APK.stat().st_size
require(measure["candidate_bytes"]==size and size<measure["unoptimized_bytes"],"no measured R8 reduction")
require(measure["published_baseline_bytes"]==45816,"unexpected published baseline size")
if R["maximum_candidate_bytes"] is not None:
    require(size<=R["maximum_candidate_bytes"],"additional size growth exceeds predeclared review threshold")
else:
    require("APK size no issue" in R["owner_approval"],"explicit owner size approval required")
size_policy = ("Owner accepted measured size growth; no arbitrary size ceiling for this candidate." if R["maximum_candidate_bytes"] is None else f"Final size bounded by {R['maximum_candidate_bytes']} bytes.")
before=test_summary(P/"unoptimized-tests")
after=test_summary(P/"optimized-tests")
require(before==after,"optimization changed test coverage")
lint=ET.parse(P/"lint-results-debug.xml").getroot()
require(not any(i.attrib.get("severity","").lower() in ("error","fatal") for i in lint.iter("issue")),"Android lint errors")
audit=json.loads((P/"publisher-certificate-audit.json").read_text())
require(audit["source_commit"]==SOURCE and not audit["blocking_findings"],"publisher certificate audit did not pass")
pins=audit["candidate_pins"]
require(len(pins)==11 and len(set(pins.values()))==11,"missing/duplicate publisher identities")
candidate_cert=cert(P/"candidate-certificate.txt")
baseline_cert=cert(P/"baseline-certificate.txt")
require(candidate_cert!=baseline_cert and candidate_cert not in pins.values(),"test signer is a production signer")
badging=(P/"candidate-badging.txt").read_text()
require("package: name='com.artcraft.launcher.test' versionCode='14' versionName='0.1.0-android.14'" in badging,"candidate identity mismatch")
require("package: name='com.artcraft.launcher' versionCode='10' versionName='0.1.0-android.10'" in (P/"baseline-badging.txt").read_text(),"baseline identity mismatch")
manifest=ET.parse(ROOT/"launcher-android/app/src/main/AndroidManifest.xml").getroot()
ns="{http://schemas.android.com/apk/res/android}"
perms={p.attrib.get(ns+"name") for p in manifest.findall("uses-permission")}
require(perms=={"android.permission.INTERNET","android.permission.REQUEST_INSTALL_PACKAGES"},"unexpected APK permissions")
require(manifest.find("application").attrib.get(ns+"usesCleartextTraffic")=="false","cleartext traffic allowed")
provider=manifest.find("application/provider")
require(provider is not None and provider.attrib.get(ns+"exported")=="false" and provider.attrib.get(ns+"grantUriPermissions")=="true","unsafe provider declaration")
with zipfile.ZipFile(APK) as z:
    names=z.namelist()
    require(z.testzip() is None and not any(n.startswith("lib/") for n in names),"invalid ZIP or unexpected native library")
    require("classes.dex" in names,"missing executable payload")
    props=z.read("assets/verified-signers.properties").decode()
    packaged=dict(l.split("=",1) for l in props.splitlines() if l)
    expected={k:v for k,v in pins.items() if k not in audit["registry_pins"]}
    require(packaged==expected,"packaged certificate trust differs from audit")
    icons=[n for n in names if n.endswith("/ac_brand_icon.webp")]
    require(len(icons)==1,"missing approved icon")
    baseline_icon=run("git","show",BASE+":launcher-android/app/src/main/res/drawable-nodpi/ac_brand_icon.webp")
    source_icon=(ROOT/"launcher-android/app/src/main/res/drawable-nodpi/ac_brand_icon.webp").read_bytes()
    require(baseline_icon==source_icon==z.read(icons[0]),"approved icon bytes changed")
    icon_sha=hashlib.sha256(baseline_icon).hexdigest()
src=ROOT/"launcher-android/app/src/main/java/com/artcraft/launcher"
main=(src/"MainActivity.java").read_text()
catalog=(src/"CatalogClient.java").read_text()
queue=(src/"DownloadQueue.java").read_text()
require("ACTION_DELETE" not in main and "ACTION_UNINSTALL_PACKAGE" not in main,"uninstall path introduced")
require("registerReceiver(" not in main and "ACTION_DOWNLOAD_COMPLETE" not in main,"download receiver reintroduced")
require(not any((node.text or "").strip() or (node.tail or "").strip() for node in manifest.iter()),"unexpected literal text in manifest")
for marker in ['#000000','#30363B','#087F75','"Update All"','"Install All"','moveTaskToBack(true)','foregroundActive=false','ui.removeCallbacks(progressPoll)','stageVerifiedApk','download_preview']:
    require(marker in main,"required native behavior missing: "+marker)
require("MAX=13" in queue and "MAX_APK_BYTES" in catalog,"resource bounds missing")
require("button.setMinHeight(dp(48))" in main and "LauncherLayout.columns(" in main and "addQuickActions(page)" in main,"responsive layout changes missing")
require("new LinearLayout.LayoutParams(-2,dp(34))" not in main,"clipped fixed-height filter restored")
require("buildSidebar(workspace)" in main and "LauncherLayout.useSidebar(" in main and "LauncherLayout.stackCardFooter(" in main and "onSaveInstanceState(" in main,"hybrid adaptive layout missing")
require("newSingleThreadExecutor()" in main and "getUsableSpace()" in main,"worker/storage safeguards missing")
require("R.drawable.ic_workspace_settings" in main and "R.drawable.ic_workspace_chevron" in main and 'expanded?"Collapse":"Expand"' in main,"minimal pictograph/disclosure changes missing")
require('text("⚙"' not in main and 'expanded?"−":"' not in main,"legacy emoji or tiny disclosure restored")
for icon in ("ic_workspace_settings","ic_workspace_chevron"):
    drawable=ET.parse(ROOT/"launcher-android/app/src/main/res/drawable"/(icon+".xml")).getroot()
    require(drawable.tag=="vector" and drawable.find("path") is not None,"missing vector icon "+icon)
# Review identifies source/host evidence; no physical performance, power or input claim.
test_evidence=f"Unoptimized and optimized JUnit: {after['tests']} tests each, 0 failures/errors/skips; XML retained"
source_evidence=f"Reviewed native source parent {R['reviewed_parent']}; final commit {SOURCE}; baseline diff retained"
report={"schema_version":1,"app":"artcraft-launcher","source_commit":SOURCE,"apk_sha256":digest(APK),"apk_size_bytes":size,
        "baseline":R["baseline"]+" / "+BASE,"review_method":R["review_method"],"blocking_findings":[],
        "limitations":R["scope_limitations"],"review_findings_resolved":R["addressed_findings"],
        "gates":{
 "code_review":gate("Native source review, baseline comparison, Android lint and tests",[source_evidence,test_evidence,"lint-results-debug.xml: no errors/fatal issues"],["Owner confirms full native feature parity on tablet"]),
 "performance":gate("Source-level review of bounded sequential worker and network/foreground update paths",["Single background executor; DownloadManager owns transfer; bounded five-page release scan and exact tag lookup","No repeated foreground polling when paused or APK ready",test_evidence],["Measure cold/warm launch, catalogue latency and download throughput versus Android.10"]),
 "memory":gate("Review bounded inputs, queue and streaming file I/O",["Queue maximum 13; network text maximum 8,000,000 characters; APK maximum 2 GiB; streamed verification and storage check",test_evidence],["Measure PSS during 41-card browsing, repeated release checks and large APK verification"]),
 "gpu":gate("Inspect native APK and rendering implementation",["APK contains Java DEX and native Android view resources, no GPU engine/native libraries","No new GPU pipelines or shaders"],["Compare native view scrolling/frame times on HONOR tablet"],"not_applicable","GPU compute, texture and shader optimization are inapplicable to this Java-only native dashboard; native UI rendering still requires device testing."),
 "input":gate("Review native views and Back routing; Android lint",["Android widget interactions retained; Back moves task to background; installer requires explicit confirmation","lint-results-debug.xml: no errors/fatal issues"],["Touch, trackpad, keyboard, stylus click, menu scrolling, Back, rotation and dialog focus"]),
 "battery_thermal":gate("Review foreground polling lifecycle and background work ownership",["Polling removed onPause and when APK ready; one worker; system DownloadManager manages transfer; bounded metadata I/O"],["Measure idle and active network power, thermal and background behavior"]),
 "security":gate("Verify APK/package/cert/permissions and release-integrity regressions",[f"Verified 11 distinct publisher pins from registry and immutable stable release pairs; publisher-certificate-audit.json",f"Disposable test cert {candidate_cert}; differs from production {baseline_cert}","Exact GitHub asset digest plus checksum, package identity, nondecreasing update policy (strict versionCode increase), private read-only provider; no uninstall path",test_evidence],["Device permission prompt, signer mismatch, cancelled installer, Play Protect and fresh-install behavior"]),
 "ui_ux":gate("Compare approved branding and native controls; inspect candidate resources",[f"Approved Ac icon exact SHA-256 {icon_sha}; black/charcoal/teal palette retained","41-entry native catalogue; adaptive landscape sidebar/portrait tabs, compact cards, detail actions, selectable batch actions; visible progress and cancel; no silent installs"],["Check light/dark, tablet grid/table, touch targets, queue messages, safe areas and accessibility"]),
 "apk_size":gate("Measured same-commit unoptimized and optimized builds; ZIP and package verification",[f"Unoptimized {measure['unoptimized_bytes']} bytes; optimized {size} bytes; published baseline 45,816 bytes","R8 optimization; no native ABI-specific binaries; exact candidate SHA-256 verified",R["owner_approval"]],[]),
 "regression":gate("Repeat native unit tests before and after R8; verify baseline and final APK identity",[test_evidence,"Catalogue retains 13 official and 28 community entries; version/tag/asset/digest/queue tests","Baseline diff, verified icon, signatures, package identities and ZIP evidence retained"],["Run owner device regression matrix including restart/recovery, update, install, cancellation, preview channel, existing app data and native UX"])
 },
 "optimization":{"reference_size_bytes":measure["unoptimized_bytes"],"decision":"reduced","reason":f"R8 reduced same-source build from {measure['unoptimized_bytes']} to {size} bytes; previous published baseline 45,816 bytes. Added native catalogue, integrity, certificate and queue functionality. {size_policy} No functionality removed for size.","owner_approval":R["owner_approval"]}}
out=P/"golden-pretest-evidence.json"
out.write_text(json.dumps(report,indent=2)+"\n")
subprocess.run([sys.executable,str(ROOT/"tools/golden_pretest_gate.py"),str(out),str(APK),"--app","artcraft-launcher","--source",SOURCE,"--sha256",digest(APK)],check=True,cwd=ROOT)
print("Verified owner-test handoff gate; physical-device checks remain pending.")
