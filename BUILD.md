# Rebuilding v2612-r1

This is a maintainer path. Running an ordinary case only needs the published image.

Use a clean GB10 machine with Ubuntu 24.04 ARM64, CUDA 13.0 in `/usr/local/cuda-13.0`, GCC 13, GFortran, OpenMPI 4.1, Docker and NVIDIA Container Toolkit. Allow at least 60 GB free and several hours. Use a path without spaces. Do not source another OpenFOAM environment. Use a fresh checkout with no `payload/` directory. The host packages used include build-essential, gfortran, flex, bison, libfl-dev, zlib1g-dev, libreadline-dev, openmpi-bin, libopenmpi-dev, libfftw3-dev, libscotch-dev, libptscotch-dev, libboost-dev, python3 and patch.

1. Obtain the source tarball and the NVIDIA HPC SDK 26.11 ARM64 package listed in `scripts/sources.txt` under their respective licenses. The same source tarball is also inside the image at `/opt/foam/src/upstream-v2612.tgz`. The compiler package is not bundled. Read the [SDK terms](https://docs.nvidia.com/hpc-sdk/archive/26.11/pdf/EULA.pdf) first.
2. Run the local build. The script checks both hashes before extracting. It installs nothing globally. Keep its printed temporary directory until verification is complete. The script consolidates the steps from the initial native build and has not yet been run end to end from a fresh checkout.
3. Build the image and run the checks below. Then remove only your own generated payload and temporary directory if no longer needed.

```sh
JOBS=12 ./scripts/rebuild.sh /path/to/OpenFOAM-v2612.tgz /path/to/nvhpc-26-11_26.11-0_arm64.deb
docker build --platform linux/arm64 -t local-gb10:v2612-r1 .
docker run --rm --network none --gpus all local-gb10:v2612-r1 --check
```

The ARM64 GPU compile rule targets cc121. The private GCC front end wrapper changes the PIC mode only for NVIDIA's CUDA registration stub to avoid the small AArch64 GOT limit. The dependency scanner runs on the CPU. Ubuntu library paths are specified for Scotch, PT-Scotch, FFTW and Boost. Only the ten required SDK shared libraries from REDIST and their notices are selected. The staging step normalizes absolute paths in copies of the ELF files with equal-length path substitutions. The runtime uses system allocation on shared-memory GB10. Source for the numerical equations is unchanged. No byte-for-byte reproducibility claim is made.

The archive, recipe, entrypoint, test and patch are available in the image, including when GitHub is unreachable. To copy them without starting a GPU job, create a stopped container and copy `/opt/foam/src/.` to a new empty directory with `docker cp`. Remove that stopped container afterwards.
