"""Guard PDFCraft sidebar scrolling across upstream UI generations.

Older releases use egui::ScrollArea and need the Android-only source filter.
v0.23.2 moved the tools sidebar to craft-ui's Stack/Panel scroll owner; do not
inject an egui ScrollArea helper into that implementation. Validate its exact
scroll ownership and leave the new framework implementation intact.
"""
from pathlib import Path
import sys
import tomllib

HELPER = """fn pdfcraft_tools_scroll_area() -> egui::ScrollArea {
    let area = egui::ScrollArea::vertical();
    #[cfg(target_os = "android")]
    let area = area.scroll_source(egui::containers::scroll_area::ScrollSource {
        scroll_bar: true,
        drag: egui::containers::scroll_area::DragScroll::OnTouch,
        mouse_wheel: false,
    });
    area
}

"""


def apply(src: Path):
    manifest = tomllib.loads((src / "Cargo.toml").read_text())
    version = manifest["workspace"]["package"]["version"]

    if version == "0.23.2":
        tools = (src / "crates/ui-egui/src/panels/tools.rs").read_text()
        expanded = (src / "crates/ui-egui/src/panels/all_tools_ui.rs").read_text()
        stack_owner = "Stack::new().fill().scroll(Scroll::vertical()).show(ui, |ui, _| all_tools_body(app, ui));"
        assert tools.count(stack_owner) == 1, "v0.23.2 tools sidebar scroll owner changed; review before porting"
        assert "use craft::ui::layout_components::Stack;" in tools
        assert "Scroll::vertical()" in tools
        assert "egui::ScrollArea::vertical()" not in tools
        assert ".show(ui, |ui, cx|" in expanded and 'Panel::new(tl!("All tools").to_owned())' in expanded
        assert "egui::ScrollArea" not in expanded
        print("PASS: v0.23.2 tools sidebar uses the pinned craft-ui Stack/Panel scroll owners; legacy egui ScrollArea patch correctly omitted")
        return

    targets = {
        "crates/ui-egui/src/panels/tools.rs": 2,
        "crates/ui-egui/src/panels/all_tools_ui.rs": 1,
    }
    for relative, expected in targets.items():
        path = src / relative
        content = path.read_text()
        marker = "fn pdfcraft_tools_scroll_area()"
        if marker in content:
            assert content.count("pdfcraft_tools_scroll_area().auto_shrink(") == expected
            continue
        old = "egui::ScrollArea::vertical().auto_shrink([false, false])"
        assert content.count(old) == expected, f"{relative}: upstream sidebar changed"
        content = content.replace(old, "pdfcraft_tools_scroll_area().auto_shrink([false, false])") + "\n" + HELPER
        path.write_text(content)


if __name__ == "__main__":
    assert len(sys.argv) == 2
    apply(Path(sys.argv[1]))
