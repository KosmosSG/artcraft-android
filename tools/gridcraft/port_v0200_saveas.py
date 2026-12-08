"""Reuse the upstream GridCraft format selector and native Android SAF save service."""
from pathlib import Path

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("GridCraft Save As anchor drift: " + old[:100])
    return s.replace(old, new, 1)

def port(root: Path):
    ui = root / "crates/ui-egui/src"
    commands = ui / "app/commands.rs"
    backstage = ui / "backstage.rs"
    c, b = commands.read_text(), backstage.read_text()
    c = once(c, '            "saveAs" => {\n                let suggested',
        '            "saveAs" => {\n'
        '                // GC_ANDROID_SAVE_AS_FORMAT_V1: ordinary Save As opens the chooser.\n'
        '                if params.get("androidNativePicker").and_then(Json::as_bool) != Some(true) {\n'
        '                    self.open_backstage(backstage::Page::SaveAs);\n'
        '                    return;\n'
        '                }\n'
        '                let suggested')
    b = once(b, '            app.open_dialog("saveAs", json!({}));',
        '            app.open_dialog("saveAs", json!({"androidNativePicker": true}));')
    b = once(b, 'let label = if web { format!("{} (.{fmt})", lang.tr("Download")) } else { lang.tr("Browse…").to_string() };',
        'let label = if web { format!("{} (.{fmt})", lang.tr("Browse…")) } else { lang.tr("Browse…").to_string() };')
    b = once(b, 'pub const SAVE_TYPES: [(&str, &str); 4] =',
        'pub const SAVE_TYPES: [(&str, &str); 6] =')
    b = once(b, '("csv", "CSV UTF-8 (Comma delimited) (*.csv)"), ("html", "Web Page (*.html)"), ("pdf", "PDF (*.pdf)")',
        '("csv", "CSV UTF-8 (Comma delimited) (*.csv)"), ("tsv", "Tab-separated values (*.tsv)"), ("json", "GridCraft Workbook (*.json)"), ("html", "Web Page (*.html)"), ("pdf", "PDF (*.pdf)")')
    b = once(b, '        "html" => "file.exportHtml",\n        _ => return false,',
        '        "html" => "file.exportHtml",\n        "tsv" | "json" => "file.saveAs",\n        _ => return false,')
    b = once(b, 'A CSV file, web page or PDF is a copy: the workbook keeps its own file.',
        'Non-XLSX formats are saved as copies: the workbook keeps its own file.')
    commands.write_text(c)
    backstage.write_text(b)
    print("PASS: GridCraft format selection staged; existing SAF save service retained")
