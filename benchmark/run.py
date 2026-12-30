"""Small, native OpenFOAM v2612 CPU vs GB10 comparison. Run outside the source tree."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import time

import numpy as np


CASES = {"cavity": 4096, "cavityClipped": 12096}
STEPS = 100
REPEATS = 6
TOL = 1e-5


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def environment(script, gpu):
    # Avoid inheriting a different OpenFOAM or compiler environment.
    initial = dict(HOME=os.environ["HOME"], USER=os.environ["USER"],
                   PATH="/usr/local/bin:/usr/bin:/bin", LC_ALL="C")
    flags = "" if gpu else "WM_COMPILER=Gcc FOAM_MODULE_PREFIX=false"
    data = sp.check_output(["bash", "--noprofile", "--norc", "-c",
                            f'source "$1" {flags} >/dev/null || exit 2; env -0',
                            "foam", str(script)], env=initial)
    env = dict(pair.split("=", 1) for pair in data.decode().split("\0") if pair)
    expected = "Nvidia-gpuDPInt32Opt" if gpu else "GccDPInt32Opt"
    require(expected in env["WM_OPTIONS"], "Unexpected precision, compiler or label size")
    require(env["WM_PROJECT_VERSION"] == "v2612", "Need OpenCFD v2612")
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", LC_ALL="C")
    if not gpu:
        env["CUDA_VISIBLE_DEVICES"] = ""
    return env


def run(app, path, env, logfile, core=None):
    exe = Path(env["FOAM_APPBIN"]) / app
    with logfile.open("wb") as output:
        # Set affinity before starting the timer. Child threads inherit the mask.
        previous = os.sched_getaffinity(0)
        try:
            if core is not None:
                os.sched_setaffinity(0, core)
                require(os.sched_getaffinity(0) == set(core), "CPU affinity mismatch")
            start = time.perf_counter_ns()
            proc = sp.run([str(exe)], env=dict(env, PWD=str(path)), cwd=path, stdout=output, stderr=sp.STDOUT)
            elapsed = (time.perf_counter_ns() - start) / 1e9
        finally:
            os.sched_setaffinity(0, previous)
    log = logfile.read_text()
    require(proc.returncode == 0 and log.rstrip().endswith("End"), str(logfile))
    return elapsed, log


def prepare(folder, name, gpu, root):
    path = folder / name
    shutil.copytree(root / "tutorials/incompressible/icoFoam/cavity" / name, path)
    mesh = path / "system/blockMeshDict"
    text = mesh.read_text()
    for a, b in [(20, 20)] if name == "cavity" else [(12, 8), (12, 12), (8, 12)]:
        x, y = (64, 64) if name == "cavity" else (6*a, 6*b)
        src = f"({a} {b} 1) simpleGrading"
        require(text.count(src) == 1, src)
        text = text.replace(src, f"({x} {y} 1) simpleGrading")
    mesh.write_text(text)
    # Both tutorials and both builds use the same stricter linear solves.
    # The initial tutorial defaults failed the clipped pressure comparison.
    solution = path / "system/fvSolution"
    text, n = re.subn(r"(?m)^(\s*tolerance\s+)[^;]+;", r"\g<1>1e-9;", solution.read_text())
    require(n == 2, "velocity and pressure tolerances")
    text, n = re.subn(r"(?m)^(\s*relTol\s+)[^;]+;", r"\g<1>0;", text)
    require(n == 3, "relative tolerances")
    solution.write_text(text)
    control = path / "system/controlDict"
    text = control.read_text()
    for key, value in dict(startTime="0", endTime="0.025", deltaT="0.00025",
                           writeInterval=str(STEPS), writePrecision="15",
                           runTimeModifiable="false").items():
        text, n = re.subn(r"^"+key+r"\s+[^;]+;", f"{key} {value};", text, flags=re.M)
        require(n == 1, key)
    control.write_text(text)
    run("blockMesh", path, gpu, folder / (name+".blockMesh"))
    _, log = run("checkMesh", path, gpu, folder / (name+".checkMesh"))
    require("Mesh OK." in log and int(re.search(r"cells:\s+(\d+)", log)[1]) == CASES[name], name)
    # Same immutable template for every run. Foam headers can vary by build.
    digest = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if item.is_file():
            digest.update(str(item.relative_to(path)).encode()+b"\0"+item.read_bytes())
    return path, digest.hexdigest()


def field(path, size):
    text = path.read_text().split("internalField", 1)[1].split(";", 1)[0]
    body = text[text.index("("):].translate(str.maketrans("()", "  "))
    data = np.fromstring(body, sep=" ")
    require(len(data) == size and np.isfinite(data).all(), str(path))
    return data


def solve(out, name, template, env, core, idx, mode):
    label = f"{name}-{idx}-{mode}"
    path = out / label
    shutil.copytree(template, path)
    seconds, log = run("icoFoam", path, env, out / (label+".log"), core)
    require(re.search(r"nProcs\s*:\s*1\b", log), label)
    require(re.search(r"offloading\s*:\s*"+str(mode == "gpu").lower(), log), label)
    times = re.findall(r"^Time = (\S+)", log, re.M)
    require(len(times) == STEPS and times[-1] == "0.025", label)
    require("label=32;scalar=64" in log and "OPENFOAM=2612" in log, label)
    iterations = re.findall(r"No Iterations (\d+)", log)
    require(len(iterations) > 0, label)
    end = path / "0.025"
    fields = {v: field(end / v, CASES[name]*k) for v,k in (("U",3), ("p",1))}
    require((end / "phi").stat().st_size > 0, label)
    print(label, f"{seconds:.6f} s", flush=True)
    return seconds, sum(map(int, iterations)), fields


def benchmark():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cpu_root", type=Path)
    parser.add_argument("gpu_env", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--core", type=int, nargs="+", required=True,
                        help="Linux CPU ID(s) allowed to both serial processes")
    args = parser.parse_args()
    root = args.cpu_root.resolve()
    env = {"cpu": environment(root / "etc/bashrc", False),
           "gpu": environment(args.gpu_env.resolve(), True)}
    out = args.output.resolve()
    out.mkdir()
    with (out / "results.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["case","cells","steps","pair","first","cpu_s","gpu_s",
                         "cpu_iters","gpu_iters","U_rel_L2","p_rel_L2","input_sha256","allowed_cpu_ids"])
        for name, cells in CASES.items():
            path, digest = prepare(out, name, env["gpu"], root)
            for i in range(REPEATS + 1):
                order = ("cpu","gpu") if i % 2 else ("gpu","cpu")
                result = {m:solve(out,name,path,env[m],args.core,i,m) for m in order}
                cpu, gpu = result["cpu"], result["gpu"]
                errors = []
                for v in ("U","p"):
                    a,b = cpu[2][v], gpu[2][v]
                    require(np.linalg.norm(a) > 0, v)
                    error = np.linalg.norm(b-a) / np.linalg.norm(a)
                    require(error <= TOL, f"{v} relative L2 {error} exceeds {TOL}")
                    errors.append(f"{error:.9e}")
                writer.writerow([name,cells,STEPS,i,order[0],f"{cpu[0]:.9f}",f"{gpu[0]:.9f}",
                                 cpu[1],gpu[1],*errors,digest," ".join(map(str,args.core))])
                stream.flush()


if __name__ == "__main__":
    benchmark()
