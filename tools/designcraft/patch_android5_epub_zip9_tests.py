#!/usr/bin/env python3
"""Adapt pinned format tests to ZIP 9 fallible name accessors."""
from pathlib import Path
import os, re, sys

UPDATES = {
    "crates/epub/src/tests.rs": (
        ('assert_eq!(z.by_index(0).unwrap().name(), "mimetype");',
         'assert_eq!(z.by_index(0).unwrap().name().expect("valid ZIP entry name").as_ref(), "mimetype");'),
        ('let names: Vec<String> = z.file_names().map(str::to_string).collect();',
         'let names: Vec<String> = z.file_names().map(|name| name.expect("valid ZIP entry name").into_owned()).collect();'),
    ),
    "crates/pptx/src/tests.rs": (
        ('z.file_names().map(str::to_string).collect()',
         'z.file_names().map(|name| name.expect("valid ZIP entry name").into_owned()).collect()'),
    ),
    "crates/format/src/tests.rs": (
        ('z.file_names().filter(|n| n.starts_with("assets/")).count()',
         'z.file_names().filter(|n| n.as_ref().expect("valid ZIP entry name").starts_with("assets/")).count()'),
    ),
    "crates/idml/src/tests.rs": (
        ('f.name().starts_with(prefix)', 'f.name().expect("valid ZIP entry name").starts_with(prefix)'),
        ('f.name().starts_with("Stories/")', 'f.name().expect("valid ZIP entry name").starts_with("Stories/")'),
        ('f.name().starts_with("Spreads/")', 'f.name().expect("valid ZIP entry name").starts_with("Spreads/")'),
    ),
}
def main():
    root=Path(sys.argv[1]).resolve()
    assert root.name=="designcraft"
    assert "RUNNER_TEMP" in os.environ and root.is_relative_to(Path(os.environ["RUNNER_TEMP"]))
    for rel, changes in UPDATES.items():
        path=root/rel
        text=path.read_text()
        for old,new in changes:
            assert text.count(old)==1, "Pinned format test source changed: "+rel+": "+old
            text=text.replace(old,new,1)
        path.write_text(text)
    print("ZIP accessor inventory after test-only compatibility edits:")
    for crate in ("epub","pptx","format","idml","pdf"):
        for path in sorted((root/"crates"/crate).rglob("*.rs")):
            for lineno,line in enumerate(path.read_text().splitlines(),1):
                if re.search(r"file_names\s*\(|\.by_index\s*\(|\.name\(\)\.(?:starts_with|to_string)|enclosed_name\s*\(",line):
                    print(f"{path.relative_to(root)}:{lineno}: {line.strip()}")
    print("PASS: seven EPUB/PPTX/native format/IDML test-only ZIP 9 accessor adaptations; all assertions retained")

if __name__=="__main__":
    main()
