from pathlib import Path
import shutil
root = Path("source/photocraft/crates/ui-egui")
here = Path(__file__).parent
def patch(file, needle, new):
    path = root / file
    data = path.read_text()
    assert data.count(needle) == 1, file
    path.write_text(data.replace(needle, new))
patch("src/lib.rs", "mod app;", "mod app;\nmod assistant;")
patch("src/app/frame.rs", "        crate::dialogs::run(self, ui);", "        crate::assistant::draw(self, &ctx);\n        crate::dialogs::run(self, ui);")
patch("Cargo.toml", "[dependencies]\n", '[dependencies]\nureq = { version = "=2.12.1", default-features = false, features = ["tls"] }\n')
dest = root / "src/assistant"
dest.mkdir()
for name in ["mod.rs", "poster.rs"]:
    shutil.copyfile(here / name, dest / name)
