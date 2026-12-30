"""Summarize completed v2612 size sweeps. Only validated triplets count."""
import csv
from pathlib import Path
from statistics import median
import sys

def valid(test, reason):
    if not test:
        raise ValueError(reason)

def summarize(path):
    with path.open() as inp:
        rows=list(csv.DictReader(inp))
    print('| Cells | 1 CPU core (s) | 4 CPU cores (s) | 1 GPU + 1 host CPU core (s) | Speedup vs 1 CPU core | Speedup vs 4 CPU cores |')
    print('| ---: | ---: | ---: | ---: | ---: | ---: |')
    for n in sorted({int(row["width"]) for row in rows}):
        sels=[r for r in rows if int(r["width"])==n]
        valid(len(sels)==12,n)
        timed=[r for r in sels if int(r["round"])>0]
        order=['cpu1','cpu4','gpu']
        for i in range(4):
            seq=order if not i else order[i-1:]+order[:i-1]
            rnd=[r for r in sels if int(r['round'])==i]
            valid([r['mode'] for r in rnd]==seq, 'rotation')
            valid([int(r['position']) for r in rnd]==[1,2,3], 'position')
        for r in sels:
            valid(int(r['cells'])==n*n and int(r['linear_iterations'])>0,'case')
            valid(0<float(r['seconds'])<float('inf'),'time')
            valid(0<=float(r['max_residual'])<=1e-10,'residual')
            valid(all(0<=float(r[k])<=1e-5 for k in ['U_rel_L2','p_rel_L2']),'fields')
        a,b,g=[median(float(r["seconds"]) for r in timed if r['mode']==m) for m in order]
        print(f'| {n*n:,} | {a:.3f} | {b:.3f} | {g:.3f} | {a/g:.3f}× | {b/g:.3f}× |')

if __name__=='__main__':
    summarize(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('scale.csv'))
