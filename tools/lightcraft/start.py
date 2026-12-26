"""Android starts in the library. Leave Help, file dispatch and library errors intact."""
from pathlib import Path
import sys
def patch(s):
    old='self.ui.dialog = Some(dialog);\n            // a drop queued'
    assert s.count(old)==1
    return s.replace(old,'''if cfg!(target_os="android") && matches!(&dialog, crate::state::Dialog::Welcome { .. }) {
                self.ui.record_startup_dialog_seen();
            } else {
                self.ui.dialog = Some(dialog);
                self.defer_dropped_files();
            }
            // a drop queued''').replace('            self.defer_dropped_files();\n        }\n    }','        }\n    }',1)
p=Path(sys.argv[1])
s=p.read_text()
out=patch(s)
assert out.count('self.defer_dropped_files();')==s.count('self.defer_dropped_files();')
p.write_text(out)
