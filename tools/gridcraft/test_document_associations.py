"""Verify generated document resolver metadata; no default-app or file-content changes."""
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

A = "{http://schemas.android.com/apk/res/android}"
PACKAGE = "com.artcraft.gridcraft.documenticons.candidate"
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

def verify(builder: Path):
    sys.path.insert(0, str(builder / "lib"))
    from android_project import manifest_xml
    from file_associations import intent_filter_toml
    filters = tomllib.loads("filters = " + intent_filter_toml("gridcraft"))["filters"]
    def render(package):
        return ET.fromstring(manifest_xml({
            "package": package,
            "application": {"label": "GridCraft", "icon": "@mipmap/ic_launcher",
                "activity": [{"name": ".GridCraftActivity", "exported": True, "intent_filter": filters}]},
        }))
    target = render(PACKAGE)
    control = render("com.artcraft.gridcraft")
    other = render("com.artcraft.wordcraft")
    target_filters = target.findall("./application/activity/intent-filter")
    control_filters = control.findall("./application/activity/intent-filter")
    assert len(target_filters) == len(control_filters) == len(filters)
    count = 0
    for actual, original in zip(target_filters, control_filters):
        actions = {node.get(A + "name") for node in actual.findall("action")}
        if actions & {"android.intent.action.VIEW", "android.intent.action.SEND", "android.intent.action.SEND_MULTIPLE"}:
            assert actual.get(A + "icon") == "@mipmap/ic_launcher"
            assert actual.get(A + "label") == "GridCraft (Test)"
            actual.attrib.pop(A + "icon")
            actual.attrib.pop(A + "label")
            count += 1
        else:
            assert A + "icon" not in actual.attrib
        assert ET.tostring(actual) == ET.tostring(original), "Association matching changed"
    assert count >= 1
    assert any(node.get(A + "mimeType") == MIME for node in target.iter("data"))
    assert all(A + "icon" not in node.attrib for node in other.iter("intent-filter"))
    print(f"PASS: {count} explicit Gc document resolver icons; unchanged matching, launcher and production filters")

if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
