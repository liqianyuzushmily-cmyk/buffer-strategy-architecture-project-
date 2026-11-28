"""Reconstruct either original package's payload from preserved mappings (no Finder metadata)."""
import argparse,hashlib,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',choices=['v1','v2'],required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
if a.output.exists():p.error('Output already exists')
rows=[r for r in json.loads((ROOT/'provenance/merge_manifest.json').read_text())['files'] if r['version']==a.version]
for r in rows:
 if hashlib.sha256((ROOT/r['stored_path']).read_bytes()).hexdigest()!=r['sha256']:p.error('Preserved original changed: '+r['original_path'])
a.output.parent.mkdir(parents=True,exist_ok=True)
prefix={'v1':'NocBuffer_organized','v2':'NocProj_v2'}[a.version]
with zipfile.ZipFile(a.output,'x',compression=zipfile.ZIP_DEFLATED) as z:
 for r in rows:z.write(ROOT/r['stored_path'],prefix+'/'+r['original_path'])
print(f'Exported {len(rows)} unchanged payload files to {a.output}')
