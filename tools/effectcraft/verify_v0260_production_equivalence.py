#!/usr/bin/env python3
"""Fail closed unless the owner-tested APK differs only in Android package identity."""
import hashlib,json,re,subprocess,sys,tempfile,zipfile,difflib
from pathlib import Path
TEST="com.artcraft.effectcraft.candidate_v0260a2"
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
def main():
    test,prod,sdk,output=map(Path,sys.argv[1:])
    report={}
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
                p.write_bytes(a.read(n)); sa=clean(run(sdk/"dexdump","-a","-d",p))
                p.write_bytes(b.read(n)); sb=clean(run(sdk/"dexdump","-a","-d",p))
                assert "Class descriptor" in sa and "code" in sa.lower()
                compare(sa,sb,"DEX annotated disassembly")
    for kind in ("xmltree","permissions","badging"):
        extra=("AndroidManifest.xml",) if kind=="xmltree" else ()
        at=run(sdk/"aapt","dump",kind,test,*extra).replace(str(test),str(prod))
        bt=run(sdk/"aapt","dump",kind,prod,*extra)
        compare(normalize(at),bt,kind)
    report.update(equivalent=True,resources_package_only=True,dex_package_only=True,manifest_package_only=True,tested_sha256=sha(test),production_sha256=sha(prod),tested_bytes=test.stat().st_size,production_bytes=prod.stat().st_size,method="Exact native and non-signature payload; fixed package-only resource table normalization; annotated DEX instructions and manifest/permission/badging equivalence.")
    output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()
