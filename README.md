# foam-gpu-gb10

Run GPU-enabled OpenCFD v2612 applications on NVIDIA GB10 (DGX Spark) without compiling OpenFOAM® on the host. This is an independent community build for Linux ARM64, double precision and 32-bit labels.

[中文使用说明](https://github.com/jkrescue/foam-gpu-gb10/blob/main/README.zh-CN.md) · [Docker Hub](https://hub.docker.com/r/jkres/foam-gpu-gb10) · [Source and releases](https://github.com/jkrescue/foam-gpu-gb10/releases) · [Report a problem](https://github.com/jkrescue/foam-gpu-gb10/issues)

## Try it first

Use a GB10 with Docker and NVIDIA Container Toolkit configured for GPU access. Tested on Ubuntu 24.04 ARM64 with driver 580.126.09. The image uses CUDA 13.0 and targets compute capability 12.1. The bundled NVIDIA runtime has [separate terms](https://github.com/jkrescue/foam-gpu-gb10/blob/main/NOTICE.md). Share the original link and do not mirror the image.

```sh
docker run --rm --gpus all jkres/foam-gpu-gb10:v2612-r1 --check
```

The first run downloads the image. Both example cases run in temporary directories inside the container. Look for `PASS: simpleFoam and icoFoam`. No local case or SDK is required. The tests also work offline after the image has been pulled.

## CPU vs GPU on DGX Spark

**The CPU build was faster on both small cases.** Both versions used the same single Cortex-X925 core. The GPU build also used the integrated NVIDIA GB10 GPU. Native OpenCFD v2612 `icoFoam`, 100 steps, one warm-up then six measured runs per build. The table shows median elapsed time from launch to exit.

| Case | Cells | CPU build | GPU build | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Square cavity | 4,096 | 1.051 s | 3.821 s | 0.275× |
| Clipped cavity | 12,096 | 6.027 s | 10.167 s | 0.593× |

Speedup is CPU time divided by GPU time. Below 1× means the GPU build took longer. The results cover two small meshes and one serial solver process. Larger cases and MPI runs need separate tests. [Method, field agreement, scheduling check and raw data](benchmark/README.md).

## Run your own case

From a **writable copy of a trusted, prepared v2612 case** with a mesh, initial fields and system dictionaries, run the following in a Linux shell. The bind mount saves results in that directory under your user ID. Avoid mounting an active run. Standard applications are already compiled.

```sh
image=jkres/foam-gpu-gb10:v2612-r1
foamgb() {
    docker run --rm --gpus all --user "$(id -u):$(id -g)" \
        -v "$PWD:/work" "$image" "$@"
}
foamgb checkMesh
foamgb simpleFoam
```

If the case uses a blockMesh dictionary and has no mesh, run `foamgb blockMesh` first. Choose the solver appropriate for the case. For example, use `foamgb icoFoam` for the cavity tutorial. Pass application options as usual. The mount is writable and an application may overwrite case data.

| Command | Purpose |
| --- | --- |
| `docker run --rm "$image" --list` | List 271 compiled applications and utilities |
| `docker run --rm "$image" --version` | Check the build |
| `docker run --rm "$image" --licenses` | Read component terms |
| `docker run -it --rm --gpus all "$image" --shell` | Open a preconfigured shell inside the container |

## What has been tested

- The bundled pitzDaily check uses 12,225 cells, disables streamlines and switches the pressure smoother to `twoStageGaussSeidel`. On the test machine `simpleFoam` reported convergence after 278 iterations. Early turbulence bounding messages occurred. Other systems may take a different number of iterations.
- The cavity check runs four `icoFoam` steps with 4,096 cells and verifies output fields at time 0.004. See the [exact test script](https://github.com/jkrescue/foam-gpu-gb10/blob/main/docker/validate).
- GPU kernels were observed in separate Nsight Systems traces of the native GB10 build. Only supported operations run on the GPU. The self-test verifies GPU visibility and solver completion. It does not measure acceleration or validate physical accuracy.
- Validation covers these examples and the two small serial benchmark cases above. Other applications, larger meshes, MPI, older dictionaries and custom models need separate checks. No compiler is bundled for runtime compilation such as `coded` boundary conditions or `#codeStream`. This build targets GB10 only.

## Troubleshooting

If the GPU is invisible, check `nvidia-smi` on the host and run `docker run --rm --gpus all --entrypoint nvidia-smi "$image"`. Confirm that the driver supports CUDA 13.0, the toolkit is configured and the GPU reports compute capability 12.1. If the case fails but the self-test passes, compare its dictionaries with v2612 and check directory permissions. For support, report the image tag, driver version, failing command and a short sanitized log. Keep confidential cases private.

## Source and terms

See the [rebuild instructions](https://github.com/jkrescue/foam-gpu-gb10/blob/main/BUILD.md) for the GB10 target patch, NVIDIA HPC SDK 26.11 and build inputs. The exact upstream source archive and build recipe are included at `/opt/foam/src`. The OpenFOAM software and project scripts are GPL-3.0-or-later. Other components retain their licenses. Read the [notices and runtime restrictions](https://github.com/jkrescue/foam-gpu-gb10/blob/main/NOTICE.md) before using this build.

This independent project is not endorsed or approved by OpenCFD Limited, producer and distributor of the OpenFOAM® software via www.openfoam.com, and owner of the OPENFOAM® and OpenCFD® trade marks. No NVIDIA affiliation or endorsement is implied.
