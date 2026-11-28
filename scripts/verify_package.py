"""Check packaged bytes and the preserved payload of both input ZIPs."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
checks=json.loads((ROOT/'package_checksums.json').read_text())
errors=[]
for r in checks:
 p=ROOT/r['path']
 if not p.is_file() or sha(p)!=r['sha256']:errors.append(r['path'])
source=json.loads((ROOT/'provenance/merge_manifest.json').read_text())['files']
for r in source:
 p=ROOT/r['stored_path']
 if not p.is_file() or sha(p)!=r['sha256']:errors.append(f"{r['version']} original: {r['original_path']}")
if errors:raise SystemExit('FAIL:\n'+'\n'.join(errors))
print(f'PASS: {len(checks)} delivered files; {len(source)} source mappings verified')
print('This checks file integrity; scientific validation scope is recorded in validation/REPORT.md.')
