# GB10 cavity benchmark across mesh sizes with CPU and single-GPU runs

[中文报告](SCALING.zh-CN.md) · [Run data](scale.csv) · [Residuals](scale_residuals.csv) · [Runner](scale.py) · [Recompute](scale_summary.py)

**Four CPU ranks gave the shortest solver time on all three accepted meshes.** At one million cells the GPU build was 1.992× as fast as one CPU core. Against four CPU cores its speedup was 0.589×, meaning it took about 70% more time. The four-core CPU is the fastest configuration tested here. Full-node CPU performance remains unmeasured.

## Time to the same simulated time

All runs used native OpenCFD v2612 on one DGX Spark. Each cell count is a separate comparison. Median elapsed seconds are followed by the observed range over three timed runs. Speedup is the CPU median divided by the GPU median, calculated before rounding. Values above one favor the GPU build.

| Cells | 1 CPU core (s) | 4 CPU cores (s) | 1 GPU + 1 host CPU core (s) | Speedup vs 1 CPU core | Speedup vs 4 CPU cores |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 102,400 | 1.312 [1.311–1.316] | 0.985 [0.978–1.000] | 2.424 [2.422–2.448] | 0.541× | 0.406× |
| 495,616 | 13.646 [13.383–13.706] | 8.236 [8.218–8.247] | 9.496 [9.432–9.525] | 1.437× | 0.867× |
| 1,000,000 | 85.079 [85.019–85.235] | 25.149 [25.143–25.233] | 42.700 [38.444–43.141] | 1.992× | 0.589× |
| 5,017,600 | Warm-up rejected | Unrun | Unrun | — | — |

**Timing boundary.** A monotonic clock measures process launch through exit, including startup, input, MPI launch when applicable, solving, logs and final binary field writes. Build, meshing, checking, partitioning, reconstruction, validation and profiling are outside the timer. The four-rank run writes partitioned fields. The table assumes a reusable partition.

**One-off jobs.** The native GPU build's `decomposePar` took 2.158, 6.090 and 11.853 seconds once per accepted size, respectively. At 495,616 cells, adding the one partitioning observation to the four-core median gives an illustrative 14.33 s versus 9.50 s for the GPU build. Reusing the partition gives 8.24 s per CPU solve. The sum is a budget estimate, with no reconstruction cost, and does not measure a complete fresh workflow. These setup times are specific to that tool build.

## What is being compared

- **1 CPU core** (`cpu1` in the CSV) uses one Arm Cortex-X925 performance core, one process. **4 CPU cores** (`cpu4`) uses four X925 cores, one Open MPI 4.1.6 rank pinned per core, simple 2 × 2 × 1 decomposition. The GB10 host has ten X925 and ten A725 cores.
- **1 GPU + 1 host CPU core** (`gpu`) uses the integrated NVIDIA GB10 GPU device (compute capability 12.1). The host process is pinned to the same core as the serial CPU baseline. This single-GPU benchmark does not measure multi-GPU scaling. This controls CPU affinity only. The GPU schedules parallel work internally. Neither active core count nor sustained occupancy was measured. The separate [small-case traces](profiles.csv) document device activity for those examples only.
- Ubuntu 24.04 ARM64, driver 580.126.09, CUDA 13.0. Identical [OpenCFD v2612 source](../scripts/sources.sha256), double precision, 32-bit labels, native `icoFoam`. GCC 13.3 CPU and NVIDIA HPC SDK 26.11 GPU builds both used -O3. The GPU build targets cc121 with system unified allocation. Compiler and algorithm effects are included. This is a comparison of application configurations on one machine.
- Shared host. An eight-rank attempt overlapped other work on CPUs 15–17. A first million-cell batch also overlapped work on CPU 5. Both affected batches were excluded in full. The 320 and 704 grids used IDs 5–8, with both serial processes pinned to core 5 in their respective runs. The replacement 1000 grid and the 2240 warm-up used IDs 9, 8, 7, 6 with serial work on 9 and a pre-launch CPU load check. The published runner applies that check at every size. Core selection cannot eliminate memory, thermal or scheduler interference.

## Workload and acceptance

The standard square lid-driven cavity starts at rest. Side 0.1 m, lid speed 1 m/s and kinematic viscosity 0.01 m²/s. One cell thick with empty front and back. Each size uses the same input mesh for all three modes. Widths are 320, 704, 1000 and 2240 cells. The pressure reference is global cell zero. Four steps of 2×10⁻⁷ s advance to 8×10⁻⁷ s. PISO uses two correctors, GAMG with `twoStageGaussSeidel` for pressure, and `smoothSolver` with `symGaussSeidel` for velocity. All linear solves have tolerance 10⁻¹⁰ and zero relative tolerance.

1. Check mesh, build identity, precision, offload setting, rank count, normal exit, time steps and output fields. Require all 16 reported final residuals per run to be at most 10⁻¹⁰.
2. Map each MPI internal field back to the serial ordering using `cellProcAddressing`. Compare velocity and pressure independently to the same round's single-core CPU result using `norm(test − reference) / norm(reference)` over all internal values. Require both relative L2 differences ≤ 10⁻⁵. Over 36 accepted runs including warm-ups, the maxima were 8.49×10⁻¹¹ for U and 7.86×10⁻¹⁰ for p. These checks establish agreement for this short interval. They do not establish physical accuracy.
3. Warm up each mode once. Rotate the order for the three timed rounds so each mode occupies each position once. Use all three times. Round 0 is visible in the CSV and excluded from medians. Ranges describe observed variability only.

| Cells | 1 CPU core | 4 CPU cores | 1 GPU + 1 host CPU core |
| ---: | ---: | ---: | ---: |
| 102,400 | 330 | 427 | 331 |
| 495,616 | 699 | 742 | 699 |
| 1,000,000 | 2,422 | 1,237 | 2,491 |

The table sums the iterations across the eight pressure solves in one run. They were stable across repeats. At one million cells, MPI needed roughly half as many pressure iterations as the GPU path. Time to solution captures this difference. It cannot be interpreted as raw chip throughput.

**Failed warm-up.** The 2240 grid finished four steps on 1 CPU core in about 891 s. Its first pressure solve hit 1,000 iterations at a residual of 1.999742×10⁻¹⁰. The quality gate rejected it before the four-core CPU and single-GPU runs. The [residual log extract](scale_residuals.csv) retains this outcome. A higher iteration limit would require a separately declared rerun of all configurations.

## Reproduce

To check the table with Python alone, run `python3 benchmark/scale_summary.py` from the project root. The CSV records seconds, round, order, iteration counts, maximum reported residual, maximum Courant number and relative field differences. Each accepted run has 16 corresponding rows in `scale_residuals.csv`. The rejected warm-up contributes another 16 rows.

For a new measurement use a GB10 with a native GPU install, the [CPU build instructions](README.md#reproduce), Python 3, NumPy, Open MPI, Bash and `taskset`. Use a clean CPU tree and new output directory. The public image alone does not contain the CPU build. Run as a regular user. Set `cpu` and `gpu_env` to your own paths. Check available CPUs with `lscpu -e=CPU,MAXMHZ` and select four free X925 cores. The first ID hosts both serial modes.

```bash
cpu=/absolute/path/to/OpenFOAM-v2612
gpu_env=/absolute/path/to/gb10.sh
bash benchmark/build-cpu.sh "$cpu"
out=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for n in 320 704 1000
do
    nice -n 5 python3 -B benchmark/scale.py "$cpu" "$gpu_env" "$out" "$n" || break
    python3 benchmark/scale_summary.py "$out/$n/runs.csv" || break
done
```

To override affinity append e.g. `--cores 9 8 7 6` to the runner. Use `--prepared` only with a fresh checked mesh and four partitions. The runner keeps results and logs under the output directory. Allow disk and shared memory headroom. The original run used an external memory guard with a 30 GiB reserve.

The optional 2240 diagnostic used CPU `blockMesh` and `checkMesh` to reduce memory pressure, followed by the GPU build's `decomposePar`. Before attempting this size, also build `src/mesh/blockMesh`, `src/mesh/extrudeModel` and `src/dynamicMesh` with `wmake libso` in that order, then build `applications/utilities/mesh/generation/blockMesh` and `applications/utilities/mesh/manipulation/checkMesh` with `wmake` in the CPU environment. Expect the quality gate above to stop the run if the issue recurs.

## Reporting principles and limits

This is a project measurement. It has no SPEC certification or official OpenFOAM HPC score. The [OpenFOAM HPC benchmark suite](https://github.com/exasim-project/hpc/blob/develop/README.md) motivates reporting mesh and numerical settings. [SPECaccel reporting fields](https://www.spec.org/accel2023/Docs/result-fields.html) illustrate documenting software and using repeated measurements. The [CUDA programming model](https://docs.nvidia.com/cuda/archive/13.3.0/cuda-programming-guide/01-introduction/programming-model.html) distinguishes host resources from device threads. The [CUDA timing guide](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html#timing) explains asynchronous kernel launches.

Keep the [100-step small-case study](README.md) separate. It uses PCG/DIC, a different time step, tolerance and output format. For production choices, test a representative long 3D workload to the same physical time or converged engineering targets, tune and disclose the best CPU baseline, measure batch throughput and setup costs separately, and collect whole-system energy per validated solution if instrumentation permits. This short run establishes no universal GPU crossover size.
