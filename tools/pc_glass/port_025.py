"""Resolve the reviewed 0.24.6 Android overlay against the pinned 0.25.0 tree."""
from pathlib import Path
import re, subprocess
root = Path('source/photocraft')
def git(*args):
    return subprocess.check_output(['git','-C',str(root),*args],text=True)
paths = git('diff','--name-only','--diff-filter=U').splitlines()
assert paths == ["Cargo.toml","crates/engine-core/src/shell_commands.rs","crates/ui-egui/src/canvas/document_display.rs","crates/ui-egui/src/dialogs.rs","crates/ui-egui/src/dialogs/discard_ui.rs","crates/ui-egui/src/menus.rs","crates/ui-egui/src/menus/items.rs","crates/ui-egui/src/prefs/prefs_ui/shortcuts.rs","crates/ui-egui/src/tools/brush_picker.rs"],paths
def resolve(m):
    new, android = m.groups()
    if path == 'Cargo.toml':
        return new + '\n' + android[android.index('[profile.release.package.'):]
    if path.endswith('document_display.rs'):
        return android + new.split('\n',1)[1]
    if path.endswith('/dialogs.rs'):
        return new.split('    history_copy::run_host')[0] + android.replace('app.framework.dialogs.run(ui)', 'history_copy::run_host(app, ui)')
    if path.endswith('discard_ui.rs'):
        return new + '    }\n' + android
    if path.endswith('menus/items.rs'):
        return new + android.split('    if let Some(mask)')[0]
    if path.endswith('/shortcuts.rs'):
        return new + android.replace('shortcut_dispatch::bridged_rows()', 'shortcut_dispatch::bridged_rows(app)')
    if path.endswith('brush_picker.rs'):
        return android.split('    if props.clone_stamp')[0] + new
    return new + android
for path in paths:
    p = root/path
    s,n = re.subn(r'^<<<<<<< ours\n(.*?)^=======\n(.*?)^>>>>>>> theirs\n',resolve,p.read_text(),flags=re.M|re.S)
    assert n == (2 if path.endswith('/shortcuts.rs') else 1) and '<<<<<<<' not in s, path
    p.write_text(s)
    git('add',path)
assert not git('ls-files','-u')
