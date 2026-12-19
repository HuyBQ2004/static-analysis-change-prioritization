from pathlib import Path
import subprocess as sp
import json
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[1]
repos=root/'data/phase3'
repos.mkdir(exist_ok=True,parents=True)
lock=root/'phase3/heads.json'
pins=json.loads(lock.read_bytes()) if lock.exists() else {}
def fetch(slug):
    path=repos/slug.split('/')[1]
    if not path.exists():
        p=sp.run(['git','clone','--bare','--single-branch','--no-tags','-q','https://github.com/'+slug+'.git',str(path)],capture_output=True)
        if p.returncode:
            raise RuntimeError((slug,p.stderr[-300:]))
    cmd=['git','--git-dir',str(path)]
    if slug in pins:
        if sp.run(cmd+['cat-file','-e',pins[slug]+'^{commit}'],capture_output=True).returncode:
            sp.run(cmd+['fetch','--no-tags','origin',pins[slug]],check=True)
        print(slug,pins[slug],flush=True)
    else:
        print(slug,sp.check_output(cmd+['rev-parse','HEAD']).decode().strip(),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:
        for names in ['projects','reserve']:
            list(pool.map(fetch,(root/f'phase3/{names}.txt').read_text().splitlines()))
