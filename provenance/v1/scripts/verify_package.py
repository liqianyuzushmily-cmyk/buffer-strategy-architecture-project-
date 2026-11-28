"""Verify the delivered files against package_checksums.json."""
import hashlib
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
entries = json.loads((ROOT / "package_checksums.json").read_text())
errors = []
for row in entries:
    path = ROOT / row["path"]
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        errors.append(row["path"])
if errors:
    raise SystemExit("Changed or missing files:\n" + "\n".join(errors))
print(f"PASS: {len(entries)} packaged files verified")
