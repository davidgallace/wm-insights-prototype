"""build_dashboard.py — inject dashboard_data.json into the HTML template -> docs/index.html"""
from pathlib import Path

tpl = Path("docs/dashboard_template.html").read_text()
data = Path("docs/dashboard_data.json").read_text()
Path("docs/index.html").write_text(tpl.replace("__DATA__", data))
print(f"docs/index.html written ({len(data)/1024:.0f} KB data payload)")
