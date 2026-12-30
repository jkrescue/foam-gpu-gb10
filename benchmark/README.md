# One CPU core vs single-GPU offload on DGX Spark

**Other study** · [Four-step mesh sweep with 1 CPU core, 4 CPU cores and 1 GPU](SCALING.md) · [中文评测](SCALING.zh-CN.md)

The 100-step study below uses different numerical settings. Keep the two timing tables separate.

**OpenCFD v2612 · native Linux ARM64 · 30 December 2026**
The CPU build was faster in all six measured pairs on both small cases. The GPU build also took longer when both processes could schedule on ten performance cores. For these exact short runs, use the CPU build.

| Case | Cells | 1 CPU core | 1 GPU + 1 host CPU core | GPU speedup |
| --- | ---: | ---: | ---: | ---: |
| Square cavity | 4,096 | 1.051 [1.049, 1.062] | 3.821 [3.799, 3.860] | 0.275× |
| Clipped cavity | 12,096 | 6.027 [6.022, 6.038] | 10.167 [10.031, 10.229] | 0.593× |

Times are whole-process seconds. Brackets show the minimum and maximum over six measured runs. **Speedup = median CPU time / median GPU time.** Values above 1 mean the GPU build took less time. Use [the raw measurements](results.csv) or run `python3 benchmark/summary.py` from the repository root to check the figures.

## What was compared

- One DGX Spark, Ubuntu 24.04 ARM64. The GB10 CPU has ten Cortex-X925 and ten Cortex-A725 cores. **Both processes were pinned to one Cortex-X925 (Linux CPU 5, maximum 3.90 GHz)**. One process, no MPI decomposition, one OpenMP thread. The GPU process also used one integrated NVIDIA GB10 GPU (SM 12.1, driver 580.126.09, CUDA 13.0). Host threads share that one CPU core.
- Both native `icoFoam` executables used the same OpenCFD v2612 [upstream archive](../scripts/sources.sha256), DP, 32-bit labels. CPU used GCC 13.3.0, standard Opt (-O3), offload disabled. GPU used the native build behind `v2612-r1`, NVIDIA HPC SDK 26.11 (-O3, `-stdpar=gpu`, `cc121`), with system unified allocation. Both ran outside Docker. Toolchains and execution paths differ, so the result describes these builds as deployed. It cannot isolate silicon performance.
- Two lid-driven laminar flows from `tutorials/incompressible/icoFoam/cavity`. Square cavity uses 64 × 64 × 1. Clipped cavity uses three blocks of 72 × 48, 72 × 72 and 48 × 72, one cell thick. Both start at rest at time zero, including the clipped tutorial, without mapping a previous solution. The lid moves at 1 m/s, side length is 0.1 m, kinematic viscosity is 0.01 m²/s.
- Each run advances 100 steps of 0.00025 s to time 0.025 s. Tutorial PISO settings, two pressure corrections, PCG/DIC for pressure, smoothSolver/symGaussSeidel for velocity. Both pressure and velocity use tolerance 1e-9 and zero relative tolerance. Same mesh and inputs on both paths, final ASCII output at 15 significant digits. The solver determines inner iterations. The CSV records their sum.
- One warm-up per build and case (pair 0, excluded). Six fresh measured pairs per case, CPU first on odd pairs and GPU first on even pairs. No timing outliers removed. Elapsed time from Python's monotonic clock covers native process launch through exit including initialization, input, solving, logging and final field writes. Build, mesh creation, case copying, validation and profiling are outside the timer.

## Does pinning affect the comparison?

| Case | Cells | Serial CPU process | 1 GPU + host process | GPU speedup |
| --- | ---: | ---: | ---: | ---: |
| Square cavity | 4,096 | 1.040 [1.033, 1.049] | 3.824 [3.738, 3.963] | 0.272× |
| Clipped cavity | 12,096 | 6.013 [6.012, 6.020] | 10.116 [10.025, 10.278] | 0.594× |

Both serial builds were also allowed to schedule on all ten X925 cores (5–9 and 15–19). This lets driver threads use other cores. It is still a single solver process and does not measure MPI scaling. The repeat count, timing boundary and numerical checks are unchanged. [Scheduling comparison data](affinity.csv).

## Numerical checks and GPU activity

| Geometry | Max relative L2, U | Max relative L2, p | Total linear iterations per run (each build) |
| --- | ---: | ---: | ---: |
| Square | 1.067e-15 | 2.784e-13 | 26,043 |
| Clipped | 1.147e-15 | 4.251e-13 | 51,480 |

Maxima cover both CPU affinity settings and all measured pairs.

The first attempt kept the tutorial tolerances (pressure 1e-6, relative 0.05 then 0 on the final solve, velocity 1e-5 with relative 0). The clipped warm-up failed the pressure check at 1.31759e-4, with U at 6.48899e-7. The full initial series was excluded. We tightened the linear solves identically on both paths and reran both geometries from scratch. The comparison threshold remained unchanged. See [the excluded attempt](initial.csv).

The runner rejects a pair if either final internal field exceeds a relative L2 difference of 1e-5 against CPU, using `norm(GPU − CPU) / norm(CPU)` for velocity U and kinematic pressure p separately. Both runs use the same pressure reference. Mesh checks, normal exit, offload flags, step count, final time and output files are checked as well. This measures numerical agreement at a fixed time. Physical validation and convergence to steady flow are separate questions.

Separate untimed Nsight Systems 2025.3.2 runs of the same 100-step inputs recorded **243,062** CUDA kernel launches for the square cavity and **435,135** for the clipped cavity. See [profile totals](profiles.csv). Kernel durations cannot replace elapsed time. Initialization and dispatch can be significant on these small problems. This test does not identify a crossover size or predict performance for larger meshes, other solvers or a multicore CPU run.

## Reproduce

Use a GB10 with the native GPU build, Linux Bash, GCC 13, Python 3 and NumPy. The prebuilt Docker image alone lacks the native CPU build and full tutorials. Start in this repository with a fresh extracted upstream source tree in a separate directory. Obtain the source and verify its SHA-256 using [the input list](../scripts/sources.sha256). See [build dependencies](../BUILD.md).

```bash
cpu=/absolute/path/to/clean/OpenFOAM-v2612
gpu_env=/absolute/path/to/gb10.sh
bash benchmark/build-cpu.sh "$cpu"
lscpu -e=CPU,CORE,MAXMHZ
# Change 5 if your host numbers its performance cores differently.
OPENBLAS_NUM_THREADS=1 python3 -B benchmark/run.py \
    "$cpu" "$gpu_env" /tmp/gb10-test --core 5
python3 benchmark/summary.py /tmp/gb10-test/results.csv
```

For the scheduling check, repeat with a separate output and replace `--core 5` with `--core 5 6 7 8 9 15 16 17 18 19` for the same CPU numbering.

Use a **new** output directory each time. The CPU script builds the libraries needed for `icoFoam` and that solver only. The GPU environment script is sourced in a clean Bash process and must set up the native GB10 build. On the original machine this is `~/.local/opt/openfoam-gpu/etc/gb10.sh`. See [the example](gpu-env.example.sh) for another native installation. The runner uses the GPU installation's `blockMesh` and `checkMesh` once per case before timing either build. The input hash includes the generated mesh files and can vary with tooling.

Optional verification with `nsys` and the native `foam-gpu` command on PATH can be run separately with `bash benchmark/trace.sh /tmp/gb10-test /tmp/gb10-profiles`. Use the same GPU build for both. Timings vary with clocks and other host activity. The published results are a small single-machine measurement.
