#!/usr/bin/env python3
"""Narrow wheel repaint scheduling optimization on the protected Android.3 builder."""
from pathlib import Path
import sys
import prepare_v0220_android3_release_builder as baseline

FUNCTION = """fn feedback_repaint_delay(elapsed: Duration) -> Option<Duration> {
    let end = FEEDBACK_HOLD + FEEDBACK_FADE;
    if elapsed >= end { return None; }
    if elapsed < FEEDBACK_HOLD {
        Some(FEEDBACK_HOLD - elapsed)
    } else {
        Some(Duration::from_millis(50).min(end - elapsed))
    }
}
"""

def patch_feedback(src):
    src = baseline.exactly(src, "const ITEMS: [(&str, &str, &str); 14] = [",
                           FUNCTION + "\nconst ITEMS: [(&str, &str, &str); 14] = [", "scheduling helper")
    return baseline.exactly(src,
        "        // No redraws after the temporary notification disappears.\n        ctx.request_repaint_after(Duration::from_millis(50));",
        "        // Schedule only the next visible change; preserve input polling.\n        if let Some(delay) = feedback_repaint_delay(elapsed) { ctx.request_repaint_after(delay); }",
        "feedback-only repaint timing")

def main(root):
    baseline.NEW_VERSION = "0.22.0-android.6"
    baseline.main(root)
    # Scope MIME registration to DesignCraft in this disposable builder.
    associations = root / 'lib/file_associations.py'
    s = associations.read_text()
    s = baseline.exactly(s, '    "idml": ("application/vnd.adobe.indesign-idml-package",),', '    "designcraft": ("application/x-designcraft",),\n    "idml": ("application/vnd.adobe.indesign-idml-package",),', 'native DesignCraft MIME association')
    # Keep VIEW filters format-specific. Prefer explicit provider MIME, then an
    # exact octet-stream + extension match, then existing extension fallback.
    # Never register a broad generic MIME without an extension.
    s += '''

_original_intent_filter_toml = intent_filter_toml
def intent_filter_toml(app):
    if app != "designcraft":
        return _original_intent_filter_toml(app)
    filters = [MAIN_FILTER]
    view = '{{ actions = ["android.intent.action.VIEW"], categories = ["android.intent.category.DEFAULT"], data = [{0}] }}'
    for mime in _mime_types(app):
        filters.append(view.format('{{ mime_type = "{0}" }}'.format(mime)))
    # Retain the original explicit share and browser filters.
    import tomllib
    original = tomllib.loads("filters = " + _original_intent_filter_toml(app))["filters"]
    # Re-render original TOML elements by reusing the original generator strings.
    # The original ordering is MAIN, MIME-only VIEW, browser VIEW, SEND, path VIEW, typed path VIEW.
    mimes = _mime_types(app)
    web = ", ".join('{{ scheme = "{0}", mime_type = "{1}" }}'.format(scheme, mime)
        for mime in mimes for scheme in ("http", "https"))
    filters.append('{{ actions = ["android.intent.action.VIEW"], categories = ["android.intent.category.DEFAULT", "android.intent.category.BROWSABLE"], data = [{0}] }}'.format(web))
    share = ", ".join('{{ mime_type = "{0}" }}'.format(mime) for mime in mimes)
    filters.append('{{ actions = ["android.intent.action.SEND", "android.intent.action.SEND_MULTIPLE"], categories = ["android.intent.category.DEFAULT"], data = [{0}] }}'.format(share))
    for ext in ASSOCIATIONS[app]:
        for scheme in ("content", "file"):
            base = '{{ scheme = "{0}", host = "*", path_pattern = "{1}"'.format(scheme, _path_pattern(ext))
            filters.append(view.format(base + " }"))
            filters.append(view.format(base + ', mime_type = "application/octet-stream" }'))
            filters.append(view.format(base + ', mime_type = "*/*" }'))
    return "[" + ", ".join(filters) + "]"
'''
    associations.write_text(s)
    wheel = root / "tools/designcraft/dc_stylus_wheel.rs"
    wheel.write_text(patch_feedback(wheel.read_text()))

if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    if root == Path.cwd().resolve() or not (root / "build-debug.sh").is_file():
        raise SystemExit("Refusing to edit checked-out source")
    main(root)
