#!/usr/bin/env python3
"""Lossless ZIP compression trial, without changing app bytes or stored entry types."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile

def signature(name):
    upper = name.upper()
    return upper == "META-INF/MANIFEST.MF" or (upper.startswith("META-INF/") and upper.endswith((".SF", ".RSA", ".DSA", ".EC")))

def entries(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        result = {}
        for item in z.infolist():
            if signature(item.filename):
                continue
            assert item.filename not in result, "duplicate payload path"
            result[item.filename] = (hashlib.sha256(z.read(item)).hexdigest(), item.compress_type, item.file_size)
        return result

def repack(source, dest, report):
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(dest, "w") as out:
        assert src.testzip() is None
        sizes = []
        for i in src.infolist():
            if signature(i.filename):
                continue
            assert i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            sizes.append(dict(name=i.filename, compressed=i.compress_size, bytes=i.file_size))
            # Zipalign will rebuild padding; preserve metadata and compression method.
            payload = src.read(i)
            i.extra = b""
            out.writestr(i, payload, compress_type=i.compress_type, compresslevel=9)
    assert entries(source) == entries(dest), "payload or compression method changed"
    Path(report).write_text(json.dumps(dict(rebuilt_reference_bytes=Path(source).stat().st_size, unsigned_trial_bytes=Path(dest).stat().st_size, major_entries=sorted(sizes,key=lambda x:x["compressed"],reverse=True)[:25]),indent=2)+"\n")

def self_test():
    with tempfile.TemporaryDirectory() as d:
        a,b,r = (Path(d)/n for n in ("source.apk","dest.apk","report.json"))
        with zipfile.ZipFile(a,"w") as z:
            z.writestr("classes.dex", b"a"*10000,compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("lib/arm64-v8a/libtest.so", b"native",compress_type=zipfile.ZIP_STORED)
            z.writestr("META-INF/CERT.SF", b"signature")
        repack(a,b,r)
        assert entries(a)==entries(b)
        assert "META-INF/CERT.SF" not in zipfile.ZipFile(b).namelist()
        print("PASS: lossless repack fixture")

if __name__=="__main__":
    if sys.argv[1]=="--self-test":
        self_test()
    elif sys.argv[1]=="--compare":
        assert entries(sys.argv[2])==entries(sys.argv[3]), "APK payload mismatch"
        print("PASS: all non-signature APK entries and compression types identical")
    else:
        repack(*sys.argv[1:])
