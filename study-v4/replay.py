"""Rebuild tables in a private temporary copy and compare with archived CSVs."""
from pathlib import Path
import csv, math, runpy, shutil, sys, tempfile
root=Path(__file__).resolve().parent
def close(a,b):
    if a==b:return True
    try:return math.isclose(float(a),float(b),rel_tol=1e-8,abs_tol=1e-9)
    except ValueError:return False
def compare(a,b):
    with a.open(encoding='utf-8-sig',newline='') as f,b.open(encoding='utf-8-sig',newline='') as g:
        old,new=list(csv.reader(f)),list(csv.reader(g))
    if len(old)!=len(new):raise ValueError(f'{a.name} row count')
    for i,(r,s) in enumerate(zip(old,new),1):
        if len(r)!=len(s) or not all(close(x,y) for x,y in zip(r,s)):
            raise ValueError(f'{a.name} differs at row {i}: {r} vs {s}')
    print('PASS',a.name,flush=True)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        for name in ('phase3','phase4','results','revision4'):
            shutil.copytree(root/name,work/name)
        shutil.copy2(root/'paired_pmd.py',work)
        shutil.copytree(root/'frozen-fits',work/'data/v4fits')
        tables=work/'revision4/tables'
        for p in tables.glob('*.csv'):p.unlink()
        for script in ('base','diagnose','refit','source'):
            runpy.run_path(str(work/'revision4'/(script+'.py')),run_name='__main__')
        for original in sorted((root/'revision4/tables').glob('*.csv')):
            if original.name!='markers.csv':compare(original,tables/original.name)
