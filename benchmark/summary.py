"""Validate the recorded pairs and compute the agreed speedup (standard library only)."""
import csv
import math
from pathlib import Path
from statistics import median
import sys

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results.csv")
with path.open() as stream:
    data = list(csv.DictReader(stream))

def check(valid):
    if not valid:
        raise ValueError("Missing, invalid or incomparable measurements")

check(len(data) == 14)
check(len({r["allowed_cpu_ids"] for r in data}) == 1)
print("Allowed CPU IDs:", data[0]["allowed_cpu_ids"])
for name,n in [("cavity",4096), ("cavityClipped",12096)]:
    series = [r for r in data if r["case"] == name]
    check([int(r["pair"]) for r in series] == list(range(7)))
    check(len({r["input_sha256"] for r in series}) == 1)
    for i,row in enumerate(series):
        check(int(row["cells"]) == n and int(row["steps"]) == 100)
        check(row["first"] == ("cpu" if i % 2 else "gpu"))
        for key in ("cpu_s", "gpu_s", "cpu_iters", "gpu_iters"):
            check(0 < float(row[key]) < math.inf)
        for key in ("U_rel_L2","p_rel_L2"):
            check(0 <= float(row[key]) <= 1e-5)
    rows = series[1:]  # Pair zero is warm-up only.
    print(name)
    times = {}
    for mode in ("cpu","gpu"):
        values = [float(r[mode+"_s"]) for r in rows]
        times[mode] = median(values)
        print(f"{mode} median {median(values):.6f} s [{min(values):.6f}, {max(values):.6f}]")
    speedup = times["cpu"] / times["gpu"]
    print(f"CPU/GPU {speedup:.6f}x, GPU/CPU {1/speedup:.6f}x")
    for key in ("U_rel_L2", "p_rel_L2"):
        print(key, max(float(r[key]) for r in rows))
