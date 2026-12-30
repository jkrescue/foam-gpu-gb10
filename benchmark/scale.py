"""Short, fixed-geometry size sweep. Requires native OpenFOAM v2612 builds."""
import argparse
import csv
import os
import re
import shutil
import subprocess as sp
import time
from pathlib import Path
import numpy as np
from run import environment, require

CORES = [9, 8, 7, 6]
SIZES = (320,704,1000,2240)
STEPS = 4
END = 8e-7
LIMIT = 1e-5


def configure(root, path, n):
    shutil.copytree(root/'tutorials/incompressible/icoFoam/cavity/cavity', path)
    sysdir = path/'system'
    mesh = sysdir/'blockMeshDict'
    mesh.write_text(mesh.read_text().replace('(20 20 1)', f'({n} {n} 1)'))
    ctrl = sysdir/'controlDict'
    text = ctrl.read_text()
    for key, value in dict(endTime='8e-7', deltaT='2e-7', writeInterval='4',
                           runTimeModifiable='false', writeFormat='binary',
                           writePrecision='15', timePrecision='12').items():
        text, count = re.subn(r'^'+key+r'\s+[^;]+;', f'{key} {value};', text, flags=re.M)
        require(count == 1, key)
    ctrl.write_text(text)
    sol = sysdir/'fvSolution'
    text = sol.read_text()
    text, count = re.subn(r'(?m)^(\s*tolerance\s+)[^;]+;', r'\g<1>1e-10;', text)
    require(count == 2, "velocity and pressure")
    text = re.sub(r'(?m)^(\s*relTol\s+)[^;]+;', r'\g<1>0;', text)
    text = text.replace('PCG;', 'GAMG;').replace('preconditioner  DIC;', 'smoother        twoStageGaussSeidel;')
    require('twoStageGaussSeidel' in text, 'pressure smoother')
    sol.write_text(text)
    (sysdir/'decomposeParDict').write_text("""FoamFile
{
    version 2.0;
    format ascii;
    class dictionary;
    object decomposeParDict;
}
numberOfSubdomains 4;
method simple;
simpleCoeffs
{
    n (2 2 1);
    delta 0.001;
}
""")


def headroom(cores):
    # Wait outside the timer if another task is already using a selected core.
    def ticks():
        values={}
        for line in Path('/proc/stat').read_text().splitlines():
            key,*times=line.split()
            if key.startswith('cpu') and key[3:].isdigit():
                t=list(map(int,times[:8]))
                values[int(key[3:])]=sum(t)-t[3]-t[4]
        return values
    for attempt in range(90):
        before=ticks()
        time.sleep(1)
        after=ticks()
        if all((after[k]-before[k]) < os.sysconf('SC_CLK_TCK')*.15 for k in cores):
            return
        if attempt % 10 == 0:
            print("Waiting for unused cores",cores,flush=True)
        time.sleep(4)
    raise RuntimeError("Another task is using the selected cores")


def invoke(case, env, app, log, cores=None, mpi=False):
    if cores:
        headroom(cores)
    cmd = [str(Path(env['FOAM_APPBIN'])/app)]
    if mpi:
        cmd = ['mpirun','-np','4','--bind-to','none','bash','-c',
               'ids=('+' '.join(map(str,cores))+'); exec taskset -c "${ids[$OMPI_COMM_WORLD_LOCAL_RANK]}" "$@"',
               'rank', *cmd, '-parallel']
    mask = os.sched_getaffinity(0)
    try:
        if cores:
            os.sched_setaffinity(0, cores)
            require(os.sched_getaffinity(0)==set(cores),'affinity')
        with log.open('wb') as out:
            params = dict(cwd=case, env=dict(env,PWD=str(case)), stdout=out, stderr=sp.STDOUT)
            start = time.perf_counter_ns()
            proc = sp.run(cmd, **params)
            dt = (time.perf_counter_ns()-start)/1e9
    finally:
        os.sched_setaffinity(0,mask)
    s = log.read_text(errors='replace')
    require(proc.returncode == 0 and re.search('^End$',s,re.M), str(log))
    return dt,s


def prepare(root,gpu,folder,n,cpu=None):
    path = folder/'case'
    configure(root,path,n)
    for name in ('blockMesh','checkMesh','decomposePar'):
        tool = cpu if n==2240 and name!="decomposePar" else gpu
        dt,log = invoke(path,tool,name,folder/(name+'.log'))
        print(n,name,dt,flush=True)
        if name=='checkMesh':
            require('Mesh OK.' in log and int(re.search(r'cells:\s+(\d+)',log)[1])==n*n,'mesh')
    return dt


def binary(path, width=1, dtype='<f8'):
    with path.open('rb') as stream:
        prefix = stream.read(2048)
        require(b'LSB;label=32;scalar=64' in prefix and b'binary;' in prefix, path)
        match = re.search(rb'\n(\d+)\n\(',prefix)
        require(match, path)
        size = int(match[1])*width
        stream.seek(match.end())
        data = np.fromfile(stream,dtype=dtype,count=size)
        require(len(data)==size and stream.read(1)==b')',path)
    return data.reshape((-1,width)) if width>1 else data


def indices(case, cells):
    parts = [binary(case/f'processor{rank}/constant/polyMesh/cellProcAddressing',
                    dtype='<i4') for rank in range(4)]
    require(parts[0][0]==0 and np.array_equal(np.sort(np.concatenate(parts)),
                                             np.arange(cells)), 'global cell ordering')
    return parts


def read(case, parts, cells):
    # Collect MPI fields in the exact serial ordering, including the pressure reference.
    velocity = np.empty((cells,3))
    pressure = np.empty(cells)
    for rank, index in enumerate(parts if parts else [slice(None)]):
        work = case/f'processor{rank}' if parts else case
        path = work/'8e-07'
        velocity[index]=binary(path/'U',3)
        pressure[index]=binary(path/'p')
        require((path/'phi').stat().st_size>0, 'flux output')
    require(np.isfinite(velocity).all() and np.isfinite(pressure).all(),'nonfinite fields')
    return velocity,pressure


def solve(folder, mode, env, mapping, cells, label):
    case=folder/'case'
    log=folder/f'{label}-{mode}.log'
    mpi=mode=='cpu4'
    cores=CORES if mpi else [CORES[0]]
    dt,s=invoke(case,env,'icoFoam',log,cores,mpi)
    print(folder.name,label,mode,round(dt,4),flush=True)
    require('OPENFOAM=2612' in s and 'label=32;scalar=64' in s,log)
    require(re.search(r'nProcs\s*:\s*'+('4' if mpi else '1')+r'\b',s),log)
    require(re.search(r'offloading\s*:\s*'+str(mode=='gpu').lower(),s),log)
    times = [float(t) for t in re.findall('^Time = (\\S+)',s,re.M)]
    require(len(times)==STEPS and times[-1]==END,log)
    residuals=[float(v) for v in re.findall(r'Final residual = ([^,]+),',s)]
    require(len(residuals)==4*STEPS and all(0<=r<=1e-10 for r in residuals),log)
    count = sum(map(int,re.findall(r'No Iterations (\d+)',s)))
    fields=read(case,mapping if mpi else None,cells)
    # Move only our own generated final-time folders. The template stays at t=0.
    for rank in range(4 if mpi else 1):
        work=case/f'processor{rank}' if mpi else case
        (work/'8e-07').rename(folder/f'{label}-{mode}-{rank}')
    pressure = sum(map(int, re.findall(r'^GAMG:.*No Iterations (\d+)',s,re.M)))
    max_co = max(map(float, re.findall(r'^Courant Number.*max: (\S+)',s,re.M)))
    return dt,count,max(residuals),fields,pressure,max_co


def trial(folder, n, cpu, gpu, stream):
    mapping=indices(folder/'case',n*n)
    env={'cpu1':cpu,'cpu4':cpu,'gpu':gpu}
    order=['cpu1','cpu4','gpu']
    writer=csv.writer(stream,lineterminator='\n')
    for i in range(4):
        sequence = order if not i else order[i-1:]+order[:i-1]
        results={}
        for mode in sequence:
            results[mode]=solve(folder,mode,env[mode],mapping,n*n,i)
        reference=results['cpu1'][3]
        for position,mode in enumerate(sequence,1):
            seconds,count,residual,values,pressure,max_co=results[mode]
            errors=[np.linalg.norm(v-r)/np.linalg.norm(r) for v,r in zip(values,reference)]
            print(n,i,mode,'rel.L2',*errors,flush=True)
            writer.writerow([n,n*n,i,position,mode,f'{seconds:.9f}',count,residual,*errors,pressure,count-pressure,max_co])
            stream.flush()
            require(max(errors)<=LIMIT, f'field agreement failed for {mode}')
        del results,reference,values


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cpu_root", type=Path)
    cli.add_argument("gpu_env", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("size", type=int, choices=SIZES)
    cli.add_argument("--prepared",action="store_true",help="Use an already prepared mesh")
    cli.add_argument("--cores", type=int, nargs=4, help="CPU IDs in MPI rank order. The first core hosts the serial CPU and single-GPU runs.")
    args=cli.parse_args()
    CORES[:] = args.cores or ([5,6,7,8] if args.size in (320,704) else [9,8,7,6])
    require(len(set(CORES)) == 4 and set(CORES) <= os.sched_getaffinity(0), "need four distinct available cores")
    root=args.cpu_root.resolve()
    cpu=environment(root/"etc/bashrc",False)
    gpu=environment(args.gpu_env.resolve(),True)
    folder=args.out.resolve()/str(args.size)
    if args.prepared:
        require(not (folder/"runs.csv").exists(), "use a fresh output directory")
        for part in [folder/"case", *(folder/"case"/f"processor{i}" for i in range(4))]:
            require(not (part/"8e-07").exists(), "refusing to overwrite existing fields")
    if not args.prepared:
        folder.mkdir(parents=True)
        # On the largest grid use host tools for mesh generation and inspection.
        split_seconds = prepare(root,gpu,folder,args.size,cpu)
        (folder/"split.txt").write_text(str(split_seconds))
    require("Mesh OK." in (folder/"checkMesh.log").read_text(),"mesh")
    print(time.ctime(),flush=True)
    with (folder/"runs.csv").open("x",newline="") as stream:
        stream.write('width,cells,round,position,mode,seconds,linear_iterations,max_residual,U_rel_L2,p_rel_L2,pressure_iterations,other_iterations,max_Co\n')
        trial(folder,args.size,cpu,gpu,stream)
    print(time.ctime(),flush=True)


if __name__=="__main__":
    main()
