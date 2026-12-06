"""VectorCraft v0.20.0-only Android menu overlay.

Official v0.20 splits menus.rs into run/state/tree modules. Port the existing
v0.14 Android command bridge to those modules without removing upstream menu
commands. Every reviewed source anchor must occur exactly once or this fails
closed rather than producing a partially working Android app.
"""
from pathlib import Path
import argparse

SUPPORTED_VERSIONS = ('version = "0.20.0"', 'version = "0.21.0"', 'version = "0.23.0"', 'version = "0.24.1"', 'version = "0.25.2"')


def insert_once(source: str, old: str, new: str, label: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f"Unreviewed v0.20 VectorCraft {label} anchor (expected once, found {source.count(old)})")
    return source.replace(old, new, 1)



# This is the exact app-menu/File boundary in official VectorCraft v0.21.0.
VC_APP_MENU_BOUNDARY = '''            vec![c("About VectorCraft", "help.about"), c("Join Our Discord", "help.discord")],
        ),
        (
            "File",'''
VC_APP_MENU_WITH_ANDROID = '''            vec![c("About VectorCraft", "help.about"), c("Join Our Discord", "help.discord")],
        ),
        #[cfg(target_os = "android")]
        (
            "Vc",
            vec![
                c("About VectorCraft", "help.about"),
                Sep,
                c("Import Font (.ttf / .otf)…", "android.vectorcraft.fontImport"),
                c("Select Shared Font Folder…", "android.vectorcraft.fontFolder"),
                c("Refresh Shared Fonts", "android.vectorcraft.fontRefresh"),
                Sep,
                c("Check for VectorCraft Updates", "android.vectorcraft.updates"),
                c("Check for Updates at Startup", "android.vectorcraft.startupUpdates"),
                Sep,
                c("Graphics Diagnostics…", "android.vectorcraft.diagnostics"),
            ],
        ),
        (
            "File",'''


def add_vc_menu(source: str) -> str:
    if VC_APP_MENU_BOUNDARY in source:
        return insert_once(source, VC_APP_MENU_BOUNDARY, VC_APP_MENU_WITH_ANDROID, "top-left Vc menu")
    # v0.25.2 moved the application menu into its own macOS-only app_menu()
    # builder. The in-window Android menu bar needs a separate Vc entry before File.
    anchor = '''        (
            "File",
'''
    android_menu = '''        #[cfg(target_os = "android")]
        (
            "Vc",
            vec![
                c("About VectorCraft", "help.about"),
                Sep,
                c("Import Font (.ttf / .otf)…", "android.vectorcraft.fontImport"),
                c("Select Shared Font Folder…", "android.vectorcraft.fontFolder"),
                c("Refresh Shared Fonts", "android.vectorcraft.fontRefresh"),
                Sep,
                c("Check for VectorCraft Updates", "android.vectorcraft.updates"),
                c("Check for Updates at Startup", "android.vectorcraft.startupUpdates"),
                Sep,
                c("Graphics Diagnostics…", "android.vectorcraft.diagnostics"),
                c("Touch Shortcut Pad", "android.vectorcraft.touchPad"),
            ],
        ),
        (
            "File",
'''
    return insert_once(source, anchor, android_menu, "v0.25.2 top-left Vc menu")

def patch_v0252(builder: Path) -> None:
    upstream = builder / "source/vectorcraft"
    root = upstream / "crates/ui-egui/src"
    menus = root / "menus.rs"
    run = root / "menus/run.rs"
    state = root / "menus/state.rs"
    tree = root / "menus/tree.rs"

    # The v0.25.2 menu API moved from the old widgets/dropdowns module into
    # craft-libs' Menu/Scroll contract. Keep Android command routing local to
    # the VectorCraft UI crate; do not patch external dependencies in-place.
    s = menus.read_text()
    s = insert_once(s, "use crate::VectorcraftApp;\\n", """// Android-only one-shot menu requests polled by the existing production shell.
#[cfg(target_os = "android")]
static ANDROID_MENU_BITS: std::sync::atomic::AtomicU32 =
    std::sync::atomic::AtomicU32::new(0);
#[cfg(target_os = "android")]
static ANDROID_TOUCH_ENABLED: std::sync::atomic::AtomicBool =
    std::sync::atomic::AtomicBool::new(false);
#[cfg(target_os = "android")]
static ANDROID_STARTUP_ENABLED: std::sync::atomic::AtomicBool =
    std::sync::atomic::AtomicBool::new(false);
#[cfg(target_os = "android")]
pub fn set_android_preferences(touch: bool, startup: bool) {
    use std::sync::atomic::Ordering::Release;
    ANDROID_TOUCH_ENABLED.store(touch, Release);
    ANDROID_STARTUP_ENABLED.store(startup, Release);
}
#[cfg(target_os = "android")]
pub fn take_android_menu_bits() -> u32 {
    ANDROID_MENU_BITS.swap(0, std::sync::atomic::Ordering::AcqRel)
}

use crate::VectorcraftApp;
""", "v0.25.2 Android menu bridge")

    srun = run.read_text()
    srun = insert_once(srun,
        '    if UI_COMMANDS.iter().any(|c| c.0 == id) {\\n',
        '''    #[cfg(target_os = "android")]
    if id.starts_with("android.vectorcraft.") {
        return Ok(());
    }
    if UI_COMMANDS.iter().any(|c| c.0 == id) {
''', "v0.25.2 Android menu parameter gate")
    run_anchor = 'pub fn run_ui_command(app: &mut VectorcraftApp, id: &str, p: &Value) -> Option<Result<Value, String>> {\\n'
    srun = insert_once(srun, run_anchor, run_anchor + '''    #[cfg(target_os = "android")]
    {
        let bit = match id {
            "android.vectorcraft.fontImport" => 1,
            "android.vectorcraft.fontFolder" => 2,
            "android.vectorcraft.fontRefresh" => 4,
            "android.vectorcraft.updates" => 8,
            "android.vectorcraft.startupUpdates" => 16,
            "android.vectorcraft.touchPad" => 32,
            "android.vectorcraft.diagnostics" => 64,
            _ => 0,
        };
        if bit != 0 {
            super::ANDROID_MENU_BITS.fetch_or(bit, std::sync::atomic::Ordering::AcqRel);
            return Some(Ok(Value::Null));
        }
    }
''', "v0.25.2 Android menu command routing")

    sstate = state.read_text()
    state_anchor = 'pub fn checked(app: &VectorcraftApp, id: &str, p: &Value) -> Option<bool> {\\n'
    sstate = insert_once(sstate, state_anchor, state_anchor + '''    #[cfg(target_os = "android")]
    match id {
        "android.vectorcraft.touchPad" => return Some(super::ANDROID_TOUCH_ENABLED.load(std::sync::atomic::Ordering::Acquire)),
        "android.vectorcraft.startupUpdates" => return Some(super::ANDROID_STARTUP_ENABLED.load(std::sync::atomic::Ordering::Acquire)),
        _ => (),
    }
''', "v0.25.2 Android toggle state")

    stree = add_vc_menu(tree.read_text())
    stree = insert_once(stree,
        '                sub("Type Orientation", vec![c("Horizontal", "type.orientation.horizontal"), c("Vertical", "type.orientation.vertical")]),\\n',
        '''                sub("Type Orientation", vec![c("Horizontal", "type.orientation.horizontal"), c("Vertical", "type.orientation.vertical")]),
                #[cfg(target_os = "android")]
                Sep,
                #[cfg(target_os = "android")]
                c("Import Font (.ttf / .otf)…", "android.vectorcraft.fontImport"),
                #[cfg(target_os = "android")]
                c("Select Shared Font Folder…", "android.vectorcraft.fontFolder"),
                #[cfg(target_os = "android")]
                c("Refresh Shared Fonts", "android.vectorcraft.fontRefresh"),
''', "v0.25.2 Type font menu")
    stree = insert_once(stree,
        '            let mut window_items = vec![\\n                c("New Window", "window.newWindow"),',
        '''            let mut window_items = vec![
                #[cfg(target_os = "android")]
                c("Touch Shortcut Pad", "android.vectorcraft.touchPad"),
                #[cfg(target_os = "android")]
                Sep,
                c("New Window", "window.newWindow"),''', "v0.25.2 Window touch menu")
    stree = insert_once(stree,
        '''            "Help",
            vec![
                c("Search Commands…", "help.commandPalette"),
                Sep,
                c("Join Our Discord", "help.discord"),''',
        '''            "Help",
            vec![
                c("Search Commands…", "help.commandPalette"),
                Sep,
                #[cfg(target_os = "android")]
                c("Graphics Diagnostics…", "android.vectorcraft.diagnostics"),
                #[cfg(target_os = "android")]
                Sep,
                c("Join Our Discord", "help.discord"),''', "v0.25.2 Help diagnostics")
    stree = insert_once(stree,
        '''                c("Check for Updates…", "help.checkForUpdates"),
                c("About VectorCraft", "help.about").role(ItemRole::About).platforms(not_mac()),''',
        '''                #[cfg(not(target_os = "android"))]
                c("Check for Updates…", "help.checkForUpdates"),
                #[cfg(target_os = "android")]
                c("Check for VectorCraft Updates", "android.vectorcraft.updates"),
                #[cfg(target_os = "android")]
                c("Check for Updates at Startup", "android.vectorcraft.startupUpdates"),
                c("About VectorCraft", "help.about").role(ItemRole::About).platforms(not_mac()),''', "v0.25.2 Help updater")

    # Verify the exact craft-libs revision and its source-level scroll contract.
    # v0.25.2's menu popup owns Scroll::vertical().strips(); scroll_input consumes
    # the UI framework's normalized scroll movement, so the removed egui
    # widgets/dropdowns.rs ScrollArea patch must not be applied.
    craft_manifest = upstream / "Cargo.toml"
    craft_source = (builder / "source/craft-libs")
    popup = craft_source / "crates/ui-widgets/src/menu/popup.rs"
    scroll = craft_source / "crates/ui-contract/src/contract/body/scroll.rs"
    if "052344f6f86bbcbf44d97259a5720bf7049b2637" not in craft_manifest.read_text():
        raise RuntimeError("Unreviewed craft-libs revision for v0.25.2 menu scroll")
    if not popup.is_file() or not scroll.is_file():
        raise RuntimeError("Pinned craft-libs menu scroll source was not checked out")
    if ".scroll(Scroll::vertical().strips())" not in popup.read_text():
        raise RuntimeError("Unreviewed v0.25.2 menu popup scroll contract")
    scroll_source = scroll.read_text()
    if "core.scroll_moved(SCROLL_Y)" not in scroll_source or "core.scroll_moved(SCROLL_X)" not in scroll_source:
        raise RuntimeError("Unreviewed v0.25.2 scroll input routing")

    for path, source in ((menus, s), (run, srun), (state, sstate), (tree, stree)):
        path.write_text(source)
    print("PASS: v0.25.2 Android Vc/Type/Window/Help menu bridge and craft-libs scroll contract")

def patch(builder: Path) -> None:
    upstream = builder / "source/vectorcraft"
    manifest = (upstream / "Cargo.toml").read_text()
    if sum(manifest.count(v) for v in SUPPORTED_VERSIONS) != 1:
        raise RuntimeError("Only reviewed upstream VectorCraft v0.20.0 through v0.25.2 is supported")
    if 'version = "0.25.2"' in manifest:
        patch_v0252(builder)
        return
    root = upstream / "crates/ui-egui/src"
    menus = root / "menus.rs"
    run = root / "menus/run.rs"
    state = root / "menus/state.rs"
    tree = root / "menus/tree.rs"

    # Root module owns Android-only one-shot command routing and checked state.
    s = menus.read_text()
    s = insert_once(s, "use crate::widgets;\n", """use crate::widgets;

// Android-only one-shot requests polled by the existing production shell.
#[cfg(target_os = "android")]
static ANDROID_MENU_BITS: std::sync::atomic::AtomicU32 =
    std::sync::atomic::AtomicU32::new(0);
#[cfg(target_os = "android")]
static ANDROID_TOUCH_ENABLED: std::sync::atomic::AtomicBool =
    std::sync::atomic::AtomicBool::new(false);
#[cfg(target_os = "android")]
static ANDROID_STARTUP_ENABLED: std::sync::atomic::AtomicBool =
    std::sync::atomic::AtomicBool::new(false);
#[cfg(target_os = "android")]
pub fn set_android_preferences(touch: bool, startup: bool) {
    use std::sync::atomic::Ordering::Release;
    ANDROID_TOUCH_ENABLED.store(touch, Release);
    ANDROID_STARTUP_ENABLED.store(startup, Release);
}
#[cfg(target_os = "android")]
pub fn take_android_menu_bits() -> u32 {
    ANDROID_MENU_BITS.swap(0, std::sync::atomic::Ordering::AcqRel)
}
""", "Android menu bridge imports")

    srun = run.read_text()
    srun = insert_once(srun,
        '    if UI_COMMANDS.iter().any(|c| c.0 == id) {\n',
        '''    #[cfg(target_os = "android")]
    if id.starts_with("android.vectorcraft.") {
        return Ok(());
    }
    if UI_COMMANDS.iter().any(|c| c.0 == id) {
''', "Android UI command parameters")
    anchor = 'pub fn run_ui_command(app: &mut VectorcraftApp, id: &str, p: &Value) -> Option<Result<Value, String>> {\n'
    srun = insert_once(srun, anchor, anchor + '''    #[cfg(target_os = "android")]
    {
        let bit = match id {
            "android.vectorcraft.fontImport" => 1,
            "android.vectorcraft.fontFolder" => 2,
            "android.vectorcraft.fontRefresh" => 4,
            "android.vectorcraft.updates" => 8,
            "android.vectorcraft.startupUpdates" => 16,
            "android.vectorcraft.touchPad" => 32,
            "android.vectorcraft.diagnostics" => 64,
            _ => 0,
        };
        if bit != 0 {
            super::ANDROID_MENU_BITS.fetch_or(bit, std::sync::atomic::Ordering::AcqRel);
            return Some(Ok(Value::Null));
        }
    }
''', "Android UI command routing")

    sstate = state.read_text()
    anchor = 'pub fn checked(app: &VectorcraftApp, id: &str, p: &Value) -> Option<bool> {\n'
    sstate = insert_once(sstate, anchor, anchor + '''    #[cfg(target_os = "android")]
    match id {
        "android.vectorcraft.touchPad" => return Some(super::ANDROID_TOUCH_ENABLED.load(std::sync::atomic::Ordering::Acquire)),
        "android.vectorcraft.startupUpdates" => return Some(super::ANDROID_STARTUP_ENABLED.load(std::sync::atomic::Ordering::Acquire)),
        _ => (),
    }
''', "Android toggles")

    stree = tree.read_text()
    # Keep macOS's genuine VectorCraft app menu untouched. The in-window bar
    # skips that app menu, so add a *separate* Android-only Vc menu before File.
    # All IDs already use the verified Android JNI/Rust bridge; duplicate entries
    # under Type and Help remain as fallbacks until tablet validation.
    stree = add_vc_menu(stree)
    stree = insert_once(stree,
        '                sub("Type Orientation", vec![c("Horizontal", "type.orientation.horizontal"), c("Vertical", "type.orientation.vertical")]),\n            ],\n        ),\n        ("Select", {',
        '''                sub("Type Orientation", vec![c("Horizontal", "type.orientation.horizontal"), c("Vertical", "type.orientation.vertical")]),
                #[cfg(target_os = "android")]
                Sep,
                #[cfg(target_os = "android")]
                c("Import Font (.ttf / .otf)…", "android.vectorcraft.fontImport"),
                #[cfg(target_os = "android")]
                c("Select Shared Font Folder…", "android.vectorcraft.fontFolder"),
                #[cfg(target_os = "android")]
                c("Refresh Shared Fonts", "android.vectorcraft.fontRefresh"),
            ],
        ),
        ("Select", {''', "Type font menu")
    # Window has become an inline builder. Keep its existing upstream items.
    stree = insert_once(stree,
        '''        ("Window", {
            let mut window_items = vec![
                c("New Window", "window.newWindow"),''',
        '''        ("Window", {
            let mut window_items = vec![
                #[cfg(target_os = "android")]
                c("Touch Shortcut Pad", "android.vectorcraft.touchPad"),
                #[cfg(target_os = "android")]
                Sep,
                c("New Window", "window.newWindow"),''', "Window touch menu")
    stree = insert_once(stree,
        '''            "Help",
            vec![
                c("Join Our Discord", "help.discord"),''',
        '''            "Help",
            vec![
                #[cfg(target_os = "android")]
                c("Graphics Diagnostics…", "android.vectorcraft.diagnostics"),
                #[cfg(target_os = "android")]
                Sep,
                c("Join Our Discord", "help.discord"),''', "Help diagnostics")
    # v0.20 has a built-in official upstream updater; do not duplicate this UI
    # on Android. Keep upstream's own updater on desktop and add our Android
    # release-filtered controls under About where the existing shell expects.
    stree = insert_once(stree,
        '''                c("Check for Updates…", "help.checkForUpdates"),
                c("About VectorCraft", "help.about"),
            ],
        ),
    ]''',
        '''                #[cfg(not(target_os = "android"))]
                c("Check for Updates…", "help.checkForUpdates"),
                c("About VectorCraft", "help.about"),
                #[cfg(target_os = "android")]
                c("Check for VectorCraft Updates", "android.vectorcraft.updates"),
                #[cfg(target_os = "android")]
                c("Check for Updates at Startup", "android.vectorcraft.startupUpdates"),
            ],
        ),
    ]''', "Help update controls")

    # Match the reviewed PhotoCraft Android menu's input policy:
    # allow touch dragging and two-finger wheel gestures within menu ScrollAreas.
    # Keep upstream scrolling inertia and nested popups; do not hijack Android
    # system gestures or rewrite motion events globally.
    dropdowns = root / "widgets/dropdowns.rs"
    dropdowns_src = dropdowns.read_text()
    legacy = 'egui::ScrollArea::vertical().max_height(room).min_scrolled_height(room).show(ui, add_contents).inner'
    v0241 = 'let area = egui::ScrollArea::vertical().max_height(room).min_scrolled_height(room);'
    scroll = 'egui::ScrollArea::vertical().scroll_source(egui::containers::scroll_area::ScrollSource::ALL)'
    if dropdowns_src.count(legacy) == 1 and dropdowns_src.count(v0241) == 0:
        dropdowns_src = insert_once(dropdowns_src, legacy,
                                    legacy.replace('egui::ScrollArea::vertical()', scroll),
                                    "legacy menu scroll source (touch drag + wheel)")
    elif dropdowns_src.count(v0241) == 1 and dropdowns_src.count(legacy) == 0:
        # v0.24.1 already has position-aware menu heights and popup-width
        # retention. Do not replace the function with its v0.23.0 ancestor.
        dropdowns_src = insert_once(dropdowns_src, v0241,
                                    v0241.replace('egui::ScrollArea::vertical()', scroll),
                                    "v0.24.1 menu scroll source (touch drag + wheel)")
    else:
        raise RuntimeError("Unreviewed upstream menu_scroll; expected one compatible source form")

    # Validate all replacement targets BEFORE writing any source.
    for modified, marker in ((s, "ANDROID_MENU_BITS"),
                             (srun, "super::ANDROID_MENU_BITS"),
                             (sstate, "super::ANDROID_TOUCH_ENABLED"),
                             (stree, "android.vectorcraft.fontImport")):
        if marker not in modified:
            raise RuntimeError(f"Android overlay missing required marker {marker}")
    for path, source in ((menus, s), (run, srun), (state, sstate), (tree, stree), (dropdowns, dropdowns_src)):
        path.write_text(source)
    print("PASS: top-left Vc / Type / Help / Window Android controls and one-shot bridge")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("builder", type=Path)
    patch(parser.parse_args().builder)
