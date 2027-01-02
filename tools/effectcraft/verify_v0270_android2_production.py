#!/usr/bin/env python3
"""Verify Android.7 production rebuild against the approved isolated APK; record DEX differences."""
import hashlib,json,re,subprocess,sys,tempfile,zipfile,difflib,struct,zlib
from pathlib import Path
TEST="com.artcraft.effectcraft.candidate_edge2701"
PROD="com.artcraft.effectcraft"
def normalize(s): return s.replace(TEST,PROD).replace(TEST.replace(".","/"),PROD.replace(".","/"))
def run(*args): return subprocess.check_output([str(x) for x in args],text=True,stderr=subprocess.STDOUT)
def compare(a,b,label):
    if a!=b:
        print("\n".join(list(difflib.unified_diff(a.splitlines(),b.splitlines(),fromfile="tested",tofile="production"))[:100]))
        raise AssertionError(label+" differs beyond package identity")
def clean(s):
    out=[]
    for l in normalize(s).splitlines():
        if l.startswith(("Processing ","Opened ")): continue
        # DEX file offsets and encoded indexes are nonsemantic; decoded instructions,
        # class descriptors, flags, operands, exception tables and annotations remain.
        if re.match(r"^\s*[0-9a-fA-F]+:\s*[0-9a-fA-F ]*\|",l):
            l=l.split("|",1)[1]
        l=re.sub(r"//\s*(?:string|type|field|method|proto|call_site|method_handle)@[0-9a-fA-F]+\b","",l)
        out.append(l.rstrip())
    return "\n".join(out)
def sig(n): return bool(re.fullmatch(r"META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))",n,re.I))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def verify_dex(data):
    assert len(data)>=112 and re.fullmatch(rb"dex\n0[0-9][0-9]\x00",data[:8]),"Invalid DEX magic"
    assert struct.unpack_from("<I",data,32)[0]==len(data),"Invalid DEX file size"
    assert data[12:32]==hashlib.sha1(data[32:]).digest(),"Invalid DEX SHA-1"
    assert struct.unpack_from("<I",data,8)[0]==zlib.adler32(data[12:]),"Invalid DEX checksum"
def declared_api(disassembly):
    # Compare named, non-synthetic classes and their declared non-synthetic
    # fields/method signatures. D8 synthetic lambdas can be renamed/reordered
    # after a package change. Do not treat this inventory as behavioral proof.
    records=set()
    cls=None
    name=typ=None
    for line in disassembly.splitlines():
        m=re.match(r"\s*Class descriptor\s*:\s*'([^']+)'",line)
        if m:
            cls=m.group(1)
            if re.search(r"(?:\$\d+;|\$\$ExternalSynthetic[^;]*;)$",cls):
                cls=None
            if cls: records.add((cls,"class"))
            name=typ=None
            continue
        if cls is None: continue
        m=re.match(r"\s*name\s*:\s*'([^']+)'",line)
        if m: name=m.group(1); typ=None; continue
        m=re.match(r"\s*type\s*:\s*'([^']+)'",line)
        if m and name is not None: typ=m.group(1); continue
        m=re.match(r"\s*access\s*:\s*0x([0-9a-fA-F]+)",line)
        if m and name is not None and typ is not None:
            flags=int(m.group(1),16)
            if not flags & 0x1000 and not name.startswith(("$r8$lambda$","lambda$","access$","-$Nest$")):
                records.add((cls,name,typ,flags))
            name=typ=None
    assert records,"No DEX class/API inventory"
    return records
def main():
    test,prod,sdk,output=map(Path,sys.argv[1:])
    report={}
    dex_diffs=[]
    with zipfile.ZipFile(test) as a,zipfile.ZipFile(prod) as b:
        for z in (a,b):
            assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        names={n for n in a.namelist() if not sig(n)}
        assert names=={n for n in b.namelist() if not sig(n)}
        dex={n for n in names if re.fullmatch(r"classes\d*\.dex",n)}
        assert dex and any(n.startswith("lib/arm64-v8a/") and n.endswith(".so") for n in names)
        assert all(n.startswith("lib/arm64-v8a/") for n in names if n.startswith("lib/") and n.endswith(".so"))
        exact=names-{"AndroidManifest.xml","resources.arsc"}-dex
        for n in exact:
            assert a.read(n)==b.read(n), "Unexpected native/resource payload change: "+n
        report["native_payload_byte_identical"]=True
        report["identical_entries"]=len(exact)
        ra,rb=a.read("resources.arsc"),b.read("resources.arsc")
        old=TEST.encode("utf-16le").ljust(256,b"\0")
        new=PROD.encode("utf-16le").ljust(256,b"\0")
        assert ra.count(old)==1 and ra.replace(old,new,1)==rb, "Resource table changed beyond package name"
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"classes.dex"
            for n in sorted(dex):
                ta,tb=a.read(n),b.read(n)
                verify_dex(ta); verify_dex(tb)
                assert TEST.encode() not in tb and TEST.replace(".","/").encode() not in tb,"Test package reference in production DEX"
                p.write_bytes(ta); sa=clean(run(sdk/"dexdump","-a","-d",p))
                p.write_bytes(tb); sb=clean(run(sdk/"dexdump","-a","-d",p))
                assert "Class descriptor" in sa and "code" in sa.lower()
                for marker in ("ecNativeEditorKeys","ecShowProjectSaveDialog","ecConsumeEdgeBack","registerOnBackInvokedCallback","dispatchKeyEvent"):
                    assert marker in sa and marker in sb, "Missing approved Android bridge: "+marker
                assert declared_api(sa)==declared_api(sb),"Non-synthetic DEX class/API inventory changed"
                dex_diffs.extend(difflib.unified_diff(sa.splitlines(keepends=True),sb.splitlines(keepends=True),fromfile="tested/"+n,tofile="production/"+n))
                print("PASS: DEX checksum, disassembly, package identity, named API inventory and Back bridge",n)
    for kind in ("xmltree","permissions","badging"):
        extra=("AndroidManifest.xml",) if kind=="xmltree" else ()
        at=run(sdk/"aapt","dump",kind,test,*extra).replace(str(test),str(prod))
        bt=run(sdk/"aapt","dump",kind,prod,*extra)
        expected=normalize(at).replace("0.27.0-android.1","0.27.0-android.2").replace("16871001","16871002").replace("0x1016e59","0x1016e5a")
        compare(expected,bt,kind)
    dex_equal=not dex_diffs
    diff_file=output.parent/"DEX-COMPARISON.diff"
    diff_file.write_text("".join(dex_diffs) if dex_diffs else "No normalized DEX disassembly differences.\n")
    report.update(equivalent=dex_equal,resources_package_only=True,dex_package_only=dex_equal,manifest_package_and_version_only=True,dex_integrity_verified=True,tested_sha256=sha(test),production_sha256=sha(prod),tested_bytes=test.stat().st_size,production_bytes=prod.stat().st_size,method="Exact native and other ZIP payload entries, package-only resource table, package and version manifest comparison, DEX checksum and named API inventory; full DEX behavioral equivalence not asserted when disassembly differs.",device_verification_limitation="Production package rebuilt from the owner-tested source; production DEX not independently device-tested.",dex_diff_sha256=sha(diff_file))
    output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()

