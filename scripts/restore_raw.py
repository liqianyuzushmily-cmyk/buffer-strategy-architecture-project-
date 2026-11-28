"""Restore indexed raw data from the original project, with SHA-256 verification."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--prefix", default="", help="Result-relative path prefix, e.g. bursty_uniform/load_060/")
parser.add_argument("--source-root", type=Path, help="Override original architecture_project directory")
parser.add_argument("--copy", action="store_true", help="Copy matching files; default only lists size and count")
args = parser.parse_args()
entries = json.loads((ROOT / "raw_data_index.json").read_text())
selected = [r for r in entries if r["path"].removeprefix("results/").startswith(args.prefix)]
print(f"Matched {len(selected)} files, {sum(r['bytes'] for r in selected)/1e9:.3f} GB")
if args.copy:
    for row in selected:
        rel = Path(row["path"])
        source = args.source_root / Path(*rel.parts[2:]) if args.source_root else Path(row["source"])
        target = ROOT / rel
        if target.exists():
            if digest(target) != row["sha256"]:
                raise RuntimeError(f"Existing file differs: {target}")
            continue
        if digest(source) != row["sha256"]:
            raise RuntimeError(f"Source changed: {source}")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + ".restoring")
        shutil.copy2(source, temp)
        if digest(temp) != row["sha256"]:
            raise RuntimeError(f"Copy verification failed: {temp}")
        temp.replace(target)
    print("Restored and verified all selected files.")
