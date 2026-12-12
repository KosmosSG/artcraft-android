"""Mount PXC modules after the full pinned release overlay has been reconstructed."""
from pathlib import Path
import re, tomllib

root = Path("adapters/photocraft")
p = root/"src/lib.rs"
s = p.read_text()
def once(old, new):
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old,new,1)
once("mod ai_tools;", "mod ai_tools;\nmod pxc_graph;\nmod pxc_transport;\nmod pxc_studio;")
once("ai_menu: ai_menu::AndroidAiMenu,", "ai_menu: ai_menu::AndroidAiMenu,\n    pxc_studio: pxc_studio::Studio,")
pattern=r"(?m)^(\s*)(ai_menu: ai_menu::AndroidAiMenu::new\([^\n]+\),)\s*$"
matches=list(re.finditer(pattern,s))
assert len(matches)==1, "Expected one native AI menu initializer"
m=matches[0]
s=s[:m.end()]+ "\n"+m.group(1).split("\n")[-1]+"pxc_studio: pxc_studio::Studio::default(),"+s[m.end():]
once("        self.inner.ui(ui, _frame);", """        if self.pxc_studio.show(ui, &mut self.inner.session) {
            self.inner.sync_views();
        }
        self.inner.ui(ui, _frame);""")
p.write_text(s)
p=root/"Cargo.toml"; s=p.read_text()
assert s.count('version = "0.24.6-android.1"')==1
s=s.replace('version = "0.24.6-android.1"','version = "0.24.6-android.2"',1)
assert s.count('[dependencies]\n')==1
if "image" not in tomllib.loads(s)["dependencies"]:
    s=s.replace('[dependencies]\n','[dependencies]\nimage = { workspace = true, features = ["png"] }\n',1)
else:
    raise RuntimeError("Review existing image dependency before enabling PNG")
if "android.permission.INTERNET" not in s:
    s+='\n[[package.metadata.android.uses_permission]]\nname = "android.permission.INTERNET"\n'
assert tomllib.loads(s)["package"]["metadata"]["android"]["package"]=="com.artcraft.photocraft"
p.write_text(s)
print("PASS: Android.1 overlay preserved, native PXC module mounted, candidate package delegated to prepare.sh")
