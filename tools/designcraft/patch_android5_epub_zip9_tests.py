#!/usr/bin/env python3
"""Adapt only the pinned EPUB tests to ZIP 9's fallible name accessors."""
from pathlib import Path
import sys

def patch(source):
    changes=(
        ('assert_eq!(z.by_index(0).unwrap().name(), "mimetype");',
         'assert_eq!(z.by_index(0).unwrap().name().expect("valid ZIP entry name").as_ref(), "mimetype");'),
        ('let names: Vec<String> = z.file_names().map(str::to_string).collect();',
         'let names: Vec<String> = z.file_names().map(|name| name.expect("valid ZIP entry name").into_owned()).collect();'),
    )
    for old,new in changes:
        assert source.count(old)==1, "Pinned EPUB test source changed: "+old
        source=source.replace(old,new,1)
    return source

if __name__=="__main__":
    root=Path(sys.argv[1]).resolve()
    assert root.name=="designcraft"
    assert "RUNNER_TEMP" in __import__("os").environ and root.is_relative_to(Path(__import__("os").environ["RUNNER_TEMP"]))
    p=root/"crates/epub/src/tests.rs"
    original=p.read_text()
    p.write_text(patch(original))
    print("PASS: two EPUB test-only ZIP 9 accessor adaptations; all assertions retained")
