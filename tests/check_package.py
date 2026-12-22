"""Run from the root of the repository with PyYAML and Pillow installed."""
import json
from pathlib import Path
import yaml
from PIL import Image

root = Path("custom_components")
d = root / "sannce_local"
assert list(p for p in root.iterdir() if p.is_dir()) == [d]
manifest = json.loads((d / "manifest.json").read_text())
assert manifest["domain"] == d.name
assert all(manifest[key] for key in ("name", "documentation", "issue_tracker", "codeowners", "version"))
assert json.loads(Path("hacs.json").read_text())["name"] == manifest["name"]
with Image.open(d / "brand/icon.png") as icon:
    assert icon.size == (256, 256)
    icon.verify()
for file in d.rglob("*.json"):
    json.loads(file.read_text())
for file in d.rglob("*.py"):
    compile(file.read_text(), str(file), "exec")
def example(name):
    return yaml.safe_load((Path("examples") / (name + ".yaml")).read_text())
cards = example("manual-card")["cards"]
assert cards == example("dashboard-view")["cards"]
assert example("alarm")["triggers"]
targets = {b[a]["target"]["entity_id"] for row in cards[1:] for b in row["cards"]
           for a in ("tap_action", "hold_action") if "target" in b.get(a, {})}
names = {"stop", "take_photo", "preview_zone"}
names.update(prefix + direction for prefix in ("", "fast_") for direction in ("left", "up", "down", "right"))
assert targets == {"button.sannce_" + name for name in names}
print("Layout, metadata, icon, examples, syntax and dashboard button checks passed.")
